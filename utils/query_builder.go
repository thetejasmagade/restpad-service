package utils

import (
	"fmt"
	"strings"

	"github.com/lib/pq"
)

// Every builder returns a query and its arguments. Values from a request must
// only ever travel in the arguments, never in the query text.

// quoteColumn makes a column name from a request safe to put in a query.
// Postgres lowercases unquoted names, so this does too.
func quoteColumn(column string) string {
	return pq.QuoteIdentifier(strings.ToLower(column))
}

// Function to build Get Query
func BuildGetQuery(condID string) (string, []interface{}) {
	return "SELECT * FROM demo WHERE id = $1;", []interface{}{condID}
}

func BuildGetQueryForFilters(queryParams map[string]string) (string, []interface{}) {
	baseQuery := "SELECT * FROM demo"
	var conditions []string
	var args []interface{}

	// Add query parameters to WHERE clause if provided
	for key, value := range queryParams {
		if value != "" {
			args = append(args, value)
			conditions = append(conditions, fmt.Sprintf("%s = $%d", quoteColumn(key), len(args)))
		}
	}

	// Append WHERE clause if any conditions exist
	if len(conditions) > 0 {
		baseQuery += " WHERE " + strings.Join(conditions, " AND ")
	}

	return baseQuery + ";", args
}

// Function to build Insert Query. tableName must never come from a request.
func BuildInsertQuery(data map[string]interface{}, tableName string) (string, []interface{}) {
	var columns []string
	var placeholders []string
	var args []interface{}

	for column, value := range data {
		args = append(args, value)
		columns = append(columns, quoteColumn(column))
		placeholders = append(placeholders, fmt.Sprintf("$%d", len(args)))
	}

	columnsStr := strings.Join(columns, ", ")
	placeholdersStr := strings.Join(placeholders, ", ")

	final := fmt.Sprintf("INSERT INTO %s (%s) VALUES (%s);", tableName, columnsStr, placeholdersStr)
	return final, args
}

// Function to build Update Query
func BuildUpdateQuery(data map[string]interface{}, condID string) (string, []interface{}) {
	var setClauses []string
	var args []interface{}

	for column, value := range data {
		if column != "id" {
			args = append(args, value)
			setClauses = append(setClauses, fmt.Sprintf("%s = $%d", quoteColumn(column), len(args)))
		}
	}

	args = append(args, condID)
	setStr := strings.Join(setClauses, ", ")
	final := fmt.Sprintf("UPDATE demo SET %s WHERE id = $%d;", setStr, len(args))

	return final, args
}

// Function to build Delete Query
func BuildDeleteQuery(condID string) (string, []interface{}) {
	return "DELETE FROM demo WHERE id = $1;", []interface{}{condID}
}
