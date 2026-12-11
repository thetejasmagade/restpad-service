package mockapis

import (
	"bytes"
	"database/sql"
	"encoding/json"
	"errors"
	"net/http"
	"net/url"
	"sort"
	"strconv"

	"restpad/restpad-service/configs"
	"restpad/restpad-service/utils"
)

var (
	errRecordNotFound = &utils.RequestError{Status: http.StatusNotFound, Message: "Record not found."}
	errPaging         = utils.BadRequest("Send _page and _limit together, each as a whole number from 1.")
)

// Fields is a record as a caller sends it, by column key.
type Fields map[string]json.RawMessage

type values map[string]interface{}

// Record is one saved record of a Mock API.
type Record struct {
	id      int64
	columns []Column
	data    values
}

// MarshalJSON gives a flat object with the id first and then the columns in the
// owner's order.
func (r *Record) MarshalJSON() ([]byte, error) {
	var out bytes.Buffer
	out.WriteString(`{"id":` + strconv.FormatInt(r.id, 10))
	for _, column := range r.columns {
		value, err := json.Marshal(r.data[column.Key])
		if err != nil {
			return nil, err
		}
		// A key is only ever letters, digits and underscores.
		out.WriteString(`,"` + column.Key + `":`)
		out.Write(value)
	}
	out.WriteByte('}')
	return out.Bytes(), nil
}

// readFields checks every field against the columns. Columns that weren't sent
// are missing from the result.
func readFields(columns []Column, fields Fields) (values, error) {
	if fields == nil {
		return nil, utils.BadRequest("A record must be a JSON object.")
	}

	byKey := make(map[string]Column, len(columns))
	for _, column := range columns {
		byKey[column.Key] = column
	}
	// In order, so the same mistake always gets the same message.
	names := make([]string, 0, len(fields))
	for name := range fields {
		names = append(names, name)
	}
	sort.Strings(names)

	result := values{}
	for _, name := range names {
		column, known := byKey[name]
		if name == "id" {
			return nil, utils.BadRequest(`Leave out "id". It is assigned automatically and can't be changed.`)
		}
		if !known {
			return nil, utils.BadRequest("There is no column %q.", name)
		}
		value, err := readValue(column, fields[name])
		if err != nil {
			return nil, err
		}
		result[name] = value
	}
	return result, nil
}

// dropOwnID removes an "id" that equals the one in the URL, so that callers can
// send back a record as they received it.
func dropOwnID(id string, fields Fields) error {
	sent, ok := fields["id"]
	if !ok {
		return nil
	}
	inURL, urlErr := strconv.ParseInt(id, 10, 64)
	inBody, bodyErr := strconv.ParseInt(string(sent), 10, 64)
	if urlErr != nil || bodyErr != nil || inBody != inURL {
		return utils.BadRequest(`"id" can't be changed. Leave it out or send the record's own id.`)
	}
	delete(fields, "id")
	return nil
}

// readWholeRecord is readFields with null for each column that wasn't sent.
func readWholeRecord(columns []Column, fields Fields) (values, error) {
	result, err := readFields(columns, fields)
	if err != nil {
		return nil, err
	}
	for _, column := range columns {
		if _, sent := result[column.Key]; !sent {
			result[column.Key] = nil
		}
	}
	return result, nil
}

// readValue returns a JSON value that has the column's datatype, or nil for null.
func readValue(column Column, raw json.RawMessage) (interface{}, error) {
	var value interface{}
	// The JSON itself is valid, so this only fails for a number out of range.
	if err := json.Unmarshal(raw, &value); err != nil {
		return nil, utils.BadRequest("The value of %q is out of range.", column.Key)
	}

	var datatype string
	switch typed := value.(type) {
	case nil:
		return nil, nil
	case string:
		datatype = "string"
		if column.Type == datatype && hasNull(typed) {
			return nil, utils.BadRequest("%q can't contain a null character.", column.Key)
		}
	case float64:
		datatype = "number"
	case bool:
		datatype = "boolean"
	}
	if datatype != column.Type {
		return nil, utils.BadRequest("%q must be a %s or null.", column.Key, column.Type)
	}
	return value, nil
}

// readFilters turns query parameters into the values a record must have.
func readFilters(columns []Column, query url.Values) (values, error) {
	fields := Fields{}
	for name, given := range query {
		if name == "_page" || name == "_limit" {
			continue
		}
		var column *Column
		for i := range columns {
			if columns[i].Key == name {
				column = &columns[i]
			}
		}
		if column == nil {
			return nil, utils.BadRequest("There is no column %q to filter by.", name)
		}
		if len(given) > 1 {
			return nil, utils.BadRequest("Filter by %q only once.", name)
		}
		raw := json.RawMessage(given[0])
		if column.Type == "string" {
			raw, _ = json.Marshal(given[0])
		} else if !json.Valid(raw) || given[0] == "null" {
			return nil, utils.BadRequest("The filter %q must be a %s.", name, column.Type)
		}
		fields[name] = raw
	}
	return readFields(columns, fields)
}

// readPaging returns the LIMIT and OFFSET that _page and _limit ask for, where
// no more than maxRecords records can exist.
func readPaging(query url.Values, maxRecords int) (limit, offset int, err error) {
	if !query.Has("_page") && !query.Has("_limit") {
		return maxRecords, 0, nil
	}
	if len(query["_page"]) != 1 || len(query["_limit"]) != 1 {
		return 0, 0, errPaging
	}
	page, pageErr := strconv.Atoi(query.Get("_page"))
	limit, limitErr := strconv.Atoi(query.Get("_limit"))
	if pageErr != nil || limitErr != nil || page < 1 || limit < 1 {
		return 0, 0, errPaging
	}
	// Nothing lies beyond maxRecords, and huge numbers would overflow.
	if limit > maxRecords {
		limit = maxRecords
	}
	if page > maxRecords {
		page = maxRecords + 1
	}
	return limit, (page - 1) * limit, nil
}

// ListRecords returns the records that match the query parameters, oldest first.
func (api *MockAPI) ListRecords(query url.Values) ([]*Record, error) {
	// After a move to a smaller plan, a Mock API can hold more than it allows.
	most := api.plan.Limits.Records
	if api.RecordCount > most {
		most = api.RecordCount
	}
	limit, offset, err := readPaging(query, most)
	if err != nil {
		return nil, err
	}
	filters, err := readFilters(api.Columns, query)
	if err != nil {
		return nil, err
	}
	filtersJSON, err := json.Marshal(filters)
	if err != nil {
		return nil, err
	}
	db, err := configs.OpenConnection()
	if err != nil {
		return nil, err
	}
	// @> is true when data holds every filter's exact value.
	rows, err := db.Query(`
		SELECT id, data FROM mock_api_records
		WHERE mock_api_id = $1 AND data @> $2::jsonb
		ORDER BY id LIMIT $3 OFFSET $4`,
		api.ID, filtersJSON, limit, offset)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	records := []*Record{}
	for rows.Next() {
		record, err := api.scanRecord(rows)
		if err != nil {
			return nil, err
		}
		records = append(records, record)
	}
	return records, rows.Err()
}

func (api *MockAPI) GetRecord(id string) (*Record, error) {
	return api.oneRecord(id,
		"SELECT id, data FROM mock_api_records WHERE mock_api_id = $1 AND id = $2")
}

// CreateRecord saves a record under the next id.
func (api *MockAPI) CreateRecord(fields Fields) (*Record, error) {
	data, err := readWholeRecord(api.Columns, fields)
	if err != nil {
		return nil, err
	}
	dataJSON, err := json.Marshal(data)
	if err != nil {
		return nil, err
	}
	db, err := configs.OpenConnection()
	if err != nil {
		return nil, err
	}
	tx, err := db.Begin()
	if err != nil {
		return nil, err
	}
	defer tx.Rollback()

	// This locks the Mock API's row until the end, so requests sent together
	// can't share an id or all count the same records and pass the limit.
	record := Record{columns: api.Columns, data: data}
	err = tx.QueryRow(`
		UPDATE mock_apis SET last_record_id = last_record_id + 1
		WHERE id = $1 RETURNING last_record_id`,
		api.ID).Scan(&record.id)
	if errors.Is(err, sql.ErrNoRows) {
		return nil, errNotFound
	}
	if err != nil {
		return nil, err
	}
	var count int
	err = tx.QueryRow("SELECT count(*) FROM mock_api_records WHERE mock_api_id = $1", api.ID).Scan(&count)
	if err != nil {
		return nil, err
	}
	if count >= api.plan.Limits.Records {
		return nil, errTooManyRecords(api.plan)
	}
	_, err = tx.Exec("INSERT INTO mock_api_records (mock_api_id, id, data) VALUES ($1, $2, $3)",
		api.ID, record.id, dataJSON)
	if err != nil {
		return nil, err
	}
	return &record, tx.Commit()
}

// ReplaceRecord sets every column, to null where the caller sent nothing.
func (api *MockAPI) ReplaceRecord(id string, fields Fields) (*Record, error) {
	if err := dropOwnID(id, fields); err != nil {
		return nil, err
	}
	data, err := readWholeRecord(api.Columns, fields)
	if err != nil {
		return nil, err
	}
	return api.writeRecord(id, data, `
		UPDATE mock_api_records SET data = $3::jsonb
		WHERE mock_api_id = $1 AND id = $2 RETURNING id, data`)
}

// UpdateRecord sets only the columns the caller sent.
func (api *MockAPI) UpdateRecord(id string, fields Fields) (*Record, error) {
	if err := dropOwnID(id, fields); err != nil {
		return nil, err
	}
	data, err := readFields(api.Columns, fields)
	if err != nil {
		return nil, err
	}
	return api.writeRecord(id, data, `
		UPDATE mock_api_records SET data = data || $3::jsonb
		WHERE mock_api_id = $1 AND id = $2 RETURNING id, data`)
}

func (api *MockAPI) DeleteRecord(id string) error {
	_, err := api.oneRecord(id,
		"DELETE FROM mock_api_records WHERE mock_api_id = $1 AND id = $2 RETURNING id, data")
	return err
}

func (api *MockAPI) writeRecord(id string, data values, query string) (*Record, error) {
	dataJSON, err := json.Marshal(data)
	if err != nil {
		return nil, err
	}
	return api.oneRecord(id, query, dataJSON)
}

// oneRecord runs a query on the record with this id, which is text from the URL.
func (api *MockAPI) oneRecord(id, query string, args ...interface{}) (*Record, error) {
	number, err := strconv.ParseInt(id, 10, 64)
	if err != nil {
		return nil, errRecordNotFound
	}
	db, err := configs.OpenConnection()
	if err != nil {
		return nil, err
	}
	record, err := api.scanRecord(db.QueryRow(query, append([]interface{}{api.ID, number}, args...)...))
	if errors.Is(err, sql.ErrNoRows) {
		return nil, errRecordNotFound
	}
	return record, err
}

func (api *MockAPI) scanRecord(row scanner) (*Record, error) {
	record := Record{columns: api.Columns}
	var data []byte
	if err := row.Scan(&record.id, &data); err != nil {
		return nil, err
	}
	return &record, json.Unmarshal(data, &record.data)
}
