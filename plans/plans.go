// Package plans holds what each plan allows and finds out which plan someone is on.
package plans

import (
	"database/sql"
	"errors"
)

type Limits struct {
	// How many Mock APIs one person can have.
	MockAPIs int `json:"mock_apis"`
	// How many columns one Mock API can have.
	Columns int `json:"columns"`
	// How many records one Mock API can hold.
	Records int `json:"records"`
}

type Plan struct {
	ID   string `json:"id"`
	Name string `json:"name"`
	// In US dollars, per month. No payments are taken yet.
	PriceUSD int    `json:"price_usd"`
	Limits   Limits `json:"limits"`
}

// Free is the plan of everyone who hasn't been moved to another.
var Free = Plan{ID: "FREE", Name: "Free", PriceUSD: 0, Limits: Limits{MockAPIs: 5, Columns: 20, Records: 1_000}}

// All the plans, cheapest first. Each id is a value of users.plan.
var All = []Plan{
	Free,
	{ID: "STARTER", Name: "Starter", PriceUSD: 5, Limits: Limits{MockAPIs: 25, Columns: 50, Records: 10_000}},
	{ID: "PREMIUM", Name: "Premium", PriceUSD: 15, Limits: Limits{MockAPIs: 100, Columns: 100, Records: 100_000}},
}

// ByID returns the plan with this id, or Free for an id it doesn't know.
func ByID(id string) Plan {
	for _, plan := range All {
		if plan.ID == id {
			return plan
		}
	}
	return Free
}

type queryer interface {
	QueryRow(query string, args ...interface{}) *sql.Row
}

// Of returns the plan of the person with this Supabase user id. Only the
// database decides it: a person can change their own Supabase metadata.
// Someone not yet registered is on Free.
func Of(db queryer, userID string) (Plan, error) {
	var id string
	err := db.QueryRow("SELECT plan FROM users WHERE user_id = $1", userID).Scan(&id)
	if errors.Is(err, sql.ErrNoRows) {
		return Free, nil
	}
	if err != nil {
		return Free, err
	}
	return ByID(id), nil
}
