package mockapis

import (
	"crypto/rand"
	"database/sql"
	"encoding/hex"
	"encoding/json"
	"errors"
	"math/big"
	"regexp"

	"restpad/restpad-service/configs"
	"restpad/restpad-service/plans"

	"github.com/lib/pq"
)

const selectMockAPI = `
	SELECT id, name, api_key, allowed_domains, columns, created_at,
		(SELECT count(*) FROM mock_api_records WHERE mock_api_id = mock_apis.id),
		(SELECT plan FROM users WHERE user_id = mock_apis.owner_id)
	FROM mock_apis`

// scanner is a *sql.Row or *sql.Rows.
type scanner interface {
	Scan(...interface{}) error
}

func scanMockAPI(row scanner) (*MockAPI, error) {
	var api MockAPI
	var columns []byte
	// Null when the owner isn't registered yet, which means Free.
	var plan sql.NullString
	err := row.Scan(&api.ID, &api.Name, &api.APIKey, pq.Array(&api.AllowedDomains),
		&columns, &api.CreatedAt, &api.RecordCount, &plan)
	if errors.Is(err, sql.ErrNoRows) {
		return nil, errNotFound
	}
	if err != nil {
		return nil, err
	}
	api.CreatedAt = api.CreatedAt.UTC()
	api.plan = plans.ByID(plan.String)
	return &api, json.Unmarshal(columns, &api.Columns)
}

func randomHex(bytes int) (string, error) {
	random := make([]byte, bytes)
	_, err := rand.Read(random)
	return hex.EncodeToString(random), err
}

func newAPIKey() (string, error) { return randomHex(32) }

// A Mock API's id is the first part of its public URL, so it is kept short.
// It doesn't need to be secret: every call must also send the API Key.
const (
	idAlphabet = "0123456789abcdefghijklmnopqrstuvwxyz"
	idLength   = 5
	// Two Mock APIs can draw the same id. Draw again this many times.
	idAttempts = 5
)

func newID() (string, error) {
	id := make([]byte, idLength)
	max := big.NewInt(int64(len(idAlphabet)))
	for i := range id {
		n, err := rand.Int(rand.Reader, max)
		if err != nil {
			return "", err
		}
		id[i] = idAlphabet[n.Int64()]
	}
	return string(id), nil
}

// Mock APIs made before ids were shortened keep their 32-character hex id.
var idPattern = regexp.MustCompile(`^(?:[0-9a-z]{5}|[0-9a-f]{32})$`)

// Create saves a Mock API and its first records together, or neither.
func Create(ownerID, name string, domains []string, columns []Column, records []Fields) (*MockAPI, error) {
	db, err := configs.OpenConnection()
	if err != nil {
		return nil, err
	}
	plan, err := plans.Of(db, ownerID)
	if err != nil {
		return nil, err
	}
	api := MockAPI{RecordCount: len(records), plan: plan}
	if api.Name, err = cleanName(name); err != nil {
		return nil, err
	}
	if api.AllowedDomains, err = cleanDomains(domains); err != nil {
		return nil, err
	}
	if api.Columns, err = cleanColumns(columns, plan); err != nil {
		return nil, err
	}
	if len(records) > plan.Limits.Records {
		return nil, errTooManyRecords(plan)
	}
	rows := make([]values, len(records))
	for i, record := range records {
		if rows[i], err = readWholeRecord(api.Columns, record); err != nil {
			return nil, err
		}
	}

	if api.APIKey, err = newAPIKey(); err != nil {
		return nil, err
	}
	columnsJSON, err := json.Marshal(api.Columns)
	if err != nil {
		return nil, err
	}
	rowsJSON, err := json.Marshal(rows)
	if err != nil {
		return nil, err
	}

	tx, err := db.Begin()
	if err != nil {
		return nil, err
	}
	defer tx.Rollback()

	// One at a time for each owner, so requests sent together can't all count
	// the same Mock APIs and pass the limit.
	if _, err = tx.Exec("SELECT pg_advisory_xact_lock(hashtextextended($1, 0))", ownerID); err != nil {
		return nil, err
	}
	var count int
	if err = tx.QueryRow("SELECT count(*) FROM mock_apis WHERE owner_id = $1", ownerID).Scan(&count); err != nil {
		return nil, err
	}
	if count >= plan.Limits.MockAPIs {
		return nil, errTooMany(plan)
	}

	// ON CONFLICT leaves the transaction usable when the id is taken, so
	// another id can be tried in it.
	for attempt := 0; ; attempt++ {
		if attempt == idAttempts {
			return nil, errors.New("no free Mock API id after several attempts")
		}
		if api.ID, err = newID(); err != nil {
			return nil, err
		}
		err = tx.QueryRow(`
			INSERT INTO mock_apis (id, owner_id, name, columns, allowed_domains, api_key, last_record_id)
			VALUES ($1, $2, $3, $4, $5, $6, $7)
			ON CONFLICT (id) DO NOTHING
			RETURNING created_at`,
			api.ID, ownerID, api.Name, columnsJSON, pq.Array(api.AllowedDomains), api.APIKey, len(rows),
		).Scan(&api.CreatedAt)
		if errors.Is(err, sql.ErrNoRows) {
			continue
		}
		if err != nil {
			return nil, err
		}
		break
	}
	api.CreatedAt = api.CreatedAt.UTC()
	_, err = tx.Exec(`
		INSERT INTO mock_api_records (mock_api_id, id, data)
		SELECT $1, position, record
		FROM jsonb_array_elements($2::jsonb) WITH ORDINALITY AS sent (record, position)`,
		api.ID, rowsJSON)
	if err != nil {
		return nil, err
	}
	return &api, tx.Commit()
}

// List returns the owner's Mock APIs, newest first.
func List(ownerID string) ([]*MockAPI, error) {
	db, err := configs.OpenConnection()
	if err != nil {
		return nil, err
	}
	rows, err := db.Query(selectMockAPI+" WHERE owner_id = $1 ORDER BY created_at DESC, id", ownerID)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	apis := []*MockAPI{}
	for rows.Next() {
		api, err := scanMockAPI(rows)
		if err != nil {
			return nil, err
		}
		apis = append(apis, api)
	}
	return apis, rows.Err()
}

// Get returns one of the owner's Mock APIs.
func Get(ownerID, id string) (*MockAPI, error) {
	return findOne(id, " WHERE id = $1 AND owner_id = $2", id, ownerID)
}

// Find returns a Mock API whoever owns it. Its callers have yet to be checked.
func Find(id string) (*MockAPI, error) {
	return findOne(id, " WHERE id = $1", id)
}

func findOne(id, where string, args ...interface{}) (*MockAPI, error) {
	// Postgres refuses some text, such as a null character, with an error.
	if !idPattern.MatchString(id) {
		return nil, errNotFound
	}
	db, err := configs.OpenConnection()
	if err != nil {
		return nil, err
	}
	return scanMockAPI(db.QueryRow(selectMockAPI+where, args...))
}

// Update changes the name, the Allowed Domains or both. nil leaves one as it is.
func Update(ownerID, id string, name *string, domains *[]string) (*MockAPI, error) {
	var newDomains []string
	var err error
	if name != nil {
		cleaned, err := cleanName(*name)
		if err != nil {
			return nil, err
		}
		name = &cleaned
	}
	if domains != nil {
		if newDomains, err = cleanDomains(*domains); err != nil {
			return nil, err
		}
	}
	err = changeOne(id, `
		UPDATE mock_apis
		SET name = COALESCE($3, name), allowed_domains = COALESCE($4, allowed_domains), updated_at = now()
		WHERE id = $1 AND owner_id = $2`,
		id, ownerID, name, pq.Array(newDomains))
	if err != nil {
		return nil, err
	}
	return Get(ownerID, id)
}

// RegenerateKey gives a Mock API a new API Key. The old one stops working.
func RegenerateKey(ownerID, id string) (*MockAPI, error) {
	key, err := newAPIKey()
	if err != nil {
		return nil, err
	}
	err = changeOne(id,
		"UPDATE mock_apis SET api_key = $3, updated_at = now() WHERE id = $1 AND owner_id = $2",
		id, ownerID, key)
	if err != nil {
		return nil, err
	}
	return Get(ownerID, id)
}

// Delete removes a Mock API and its records.
func Delete(ownerID, id string) error {
	return changeOne(id, "DELETE FROM mock_apis WHERE id = $1 AND owner_id = $2", id, ownerID)
}

// changeOne runs a statement that should change the Mock API with this id.
func changeOne(id, query string, args ...interface{}) error {
	if !idPattern.MatchString(id) {
		return errNotFound
	}
	db, err := configs.OpenConnection()
	if err != nil {
		return err
	}
	result, err := db.Exec(query, args...)
	if err != nil {
		return err
	}
	changed, err := result.RowsAffected()
	if err == nil && changed == 0 {
		return errNotFound
	}
	return err
}
