// Package usage counts the calls each Mock API gets and reports them to its owner.
package usage

import (
	"restpad/restpad-service/configs"
)

// Days is how far back a report goes, today included.
const Days = 30

// Calls are counted per day in UTC.
const today = "(now() AT TIME ZONE 'UTC')::date"

// Count adds one call to the Mock API's count for today. failed is true when the
// call was answered with an error status.
func Count(mockAPIID string, failed bool) error {
	db, err := configs.OpenConnection()
	if err != nil {
		return err
	}
	errors := 0
	if failed {
		errors = 1
	}
	_, err = db.Exec(`
		INSERT INTO mock_api_daily_calls (mock_api_id, day, calls, errors)
		VALUES ($1, `+today+`, 1, $2)
		ON CONFLICT (mock_api_id, day) DO UPDATE SET
			calls = mock_api_daily_calls.calls + 1,
			errors = mock_api_daily_calls.errors + EXCLUDED.errors`,
		mockAPIID, errors)
	return err
}

type Day struct {
	Day    string `json:"day"` // 2026-12-18
	Calls  int64  `json:"calls"`
	Errors int64  `json:"errors"`
}

type MockAPI struct {
	ID          string `json:"id"`
	Name        string `json:"name"`
	ColumnCount int    `json:"column_count"`
	RecordCount int    `json:"record_count"`
	CallsToday  int64  `json:"calls_today"`
	// Over the whole report, today included.
	Calls  int64 `json:"calls"`
	Errors int64 `json:"errors"`
}

type Report struct {
	// Every day of the report, oldest first, with all the owner's Mock APIs
	// added together. Days without calls are there with zeros.
	Days []Day `json:"days"`
	// Most called first.
	MockAPIs []MockAPI `json:"mock_apis"`
}

// For reports the calls to the owner's Mock APIs over the last Days days.
func For(ownerID string) (*Report, error) {
	db, err := configs.OpenConnection()
	if err != nil {
		return nil, err
	}
	report := Report{Days: []Day{}, MockAPIs: []MockAPI{}}

	rows, err := db.Query(`
		WITH span AS (SELECT `+today+` AS last, `+today+` - ($2::int - 1) AS first)
		SELECT to_char(d.day, 'YYYY-MM-DD'), COALESCE(sum(c.calls), 0), COALESCE(sum(c.errors), 0)
		FROM span,
			generate_series(span.first, span.last, interval '1 day') AS d(day)
			LEFT JOIN mock_api_daily_calls c ON c.day = d.day::date
				AND c.mock_api_id IN (SELECT id FROM mock_apis WHERE owner_id = $1)
		GROUP BY d.day ORDER BY d.day`,
		ownerID, Days)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	for rows.Next() {
		var day Day
		if err := rows.Scan(&day.Day, &day.Calls, &day.Errors); err != nil {
			return nil, err
		}
		report.Days = append(report.Days, day)
	}
	if err := rows.Err(); err != nil {
		return nil, err
	}

	rows, err = db.Query(`
		WITH span AS (SELECT `+today+` AS last, `+today+` - ($2::int - 1) AS first)
		SELECT m.id, m.name, jsonb_array_length(m.columns),
			(SELECT count(*) FROM mock_api_records r WHERE r.mock_api_id = m.id),
			COALESCE(sum(c.calls) FILTER (WHERE c.day = span.last), 0),
			COALESCE(sum(c.calls), 0), COALESCE(sum(c.errors), 0)
		FROM span CROSS JOIN mock_apis m
			LEFT JOIN mock_api_daily_calls c ON c.mock_api_id = m.id AND c.day >= span.first
		WHERE m.owner_id = $1
		GROUP BY m.id, span.last
		ORDER BY 6 DESC, m.created_at DESC, m.id`,
		ownerID, Days)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	for rows.Next() {
		var api MockAPI
		if err := rows.Scan(&api.ID, &api.Name, &api.ColumnCount, &api.RecordCount,
			&api.CallsToday, &api.Calls, &api.Errors); err != nil {
			return nil, err
		}
		report.MockAPIs = append(report.MockAPIs, api)
	}
	return &report, rows.Err()
}
