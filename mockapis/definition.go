// Package mockapis holds the rules for Mock APIs and keeps them in the database.
package mockapis

import (
	"fmt"
	"net/http"
	"net/url"
	"regexp"
	"strconv"
	"strings"
	"time"

	"restpad/restpad-service/plans"
	"restpad/restpad-service/utils"
)

var errNotFound = &utils.RequestError{Status: http.StatusNotFound, Message: "Mock API not found."}

func errTooMany(plan plans.Plan) error {
	return &utils.RequestError{Status: http.StatusConflict, Message: fmt.Sprintf(
		"You already have %d Mock APIs, the most the %s plan allows. Delete one to make room.",
		plan.Limits.MockAPIs, plan.Name)}
}

func errTooManyRecords(plan plans.Plan) error {
	return &utils.RequestError{Status: http.StatusConflict, Message: fmt.Sprintf(
		"A Mock API on the %s plan can hold at most %s records.",
		plan.Name, withCommas(plan.Limits.Records))}
}

// withCommas writes 1000 as "1,000".
func withCommas(number int) string {
	text := strconv.Itoa(number)
	for i := len(text) - 3; i > 0; i -= 3 {
		text = text[:i] + "," + text[i:]
	}
	return text
}

type Column struct {
	Title string `json:"title"`
	Key   string `json:"key"`
	Type  string `json:"type"`
}

type MockAPI struct {
	ID             string    `json:"id"`
	Name           string    `json:"name"`
	APIKey         string    `json:"api_key"`
	AllowedDomains []string  `json:"allowed_domains"`
	Columns        []Column  `json:"columns"`
	RecordCount    int       `json:"record_count"`
	CreatedAt      time.Time `json:"created_at"`
	// The owner's, which sets how many records it can hold.
	plan plans.Plan
}

var (
	wordStart  = regexp.MustCompile(`([a-z0-9])([A-Z])`)
	separators = regexp.MustCompile(`[^A-Za-z0-9]+`)
)

// titleToKey turns "First Name" and "firstName" into "first_name". The web app
// derives keys the same way, so a change here needs the same change there.
func titleToKey(title string) string {
	spaced := wordStart.ReplaceAllString(title, "$1 $2")
	return strings.ToLower(strings.Trim(separators.ReplaceAllString(spaced, "_"), "_"))
}

// cleanName returns the name as it should be saved.
func cleanName(name string) (string, error) {
	name = strings.TrimSpace(name)
	if name == "" {
		return "", utils.BadRequest("Enter a name.")
	}
	if hasNull(name) {
		return "", utils.BadRequest("The name can't contain a null character.")
	}
	return name, nil
}

// cleanColumns returns the columns as they should be saved, with their keys.
func cleanColumns(columns []Column, plan plans.Plan) ([]Column, error) {
	if len(columns) == 0 {
		return nil, utils.BadRequest("Add at least one column.")
	}
	if len(columns) > plan.Limits.Columns {
		return nil, utils.BadRequest("A Mock API on the %s plan can have at most %d columns.",
			plan.Name, plan.Limits.Columns)
	}

	cleaned := make([]Column, len(columns))
	seen := map[string]bool{}
	for i, column := range columns {
		title := strings.TrimSpace(column.Title)
		key := titleToKey(title)
		switch {
		case title == "":
			return nil, utils.BadRequest("Column %d needs a title.", i+1)
		case hasNull(title):
			return nil, utils.BadRequest("The title of column %d can't contain a null character.", i+1)
		case key == "":
			return nil, utils.BadRequest("The title %q needs at least one letter (A-Z) or digit.", title)
		case key == "id":
			return nil, utils.BadRequest(`Every record already has an "id". Use another title than %q.`, title)
		case seen[key]:
			return nil, utils.BadRequest("More than one column becomes %q. Use another title.", key)
		}
		switch column.Type {
		case "string", "number", "boolean":
		default:
			return nil, utils.BadRequest("Choose string, number or boolean as the datatype of %q.", title)
		}
		seen[key] = true
		cleaned[i] = Column{Title: title, Key: key, Type: column.Type}
	}
	return cleaned, nil
}

// A host name or IP address with an optional port. Browsers send international
// names in their ASCII form, so other letters could never match.
var domainPattern = regexp.MustCompile(`^([a-z0-9_-]+(\.[a-z0-9_-]+)*|\[[0-9a-f:.]+\])(:[0-9]{1,5})?$`)

// cleanDomains returns the Allowed Domains as they should be saved.
func cleanDomains(domains []string) ([]string, error) {
	cleaned := []string{}
	seen := map[string]bool{}
	for _, entry := range domains {
		domain := strings.ToLower(strings.TrimSpace(entry))
		domain = strings.TrimPrefix(strings.TrimPrefix(domain, "https://"), "http://")
		domain = strings.TrimSuffix(domain, "/")
		if strings.TrimSpace(entry) == "" || seen[domain] {
			continue
		}
		if domain != "*" && !domainPattern.MatchString(domain) {
			return nil, utils.BadRequest(`%q isn't a valid Allowed Domain. Use a domain such as example.com or localhost:3000, or * for every website.`, entry)
		}
		seen[domain] = true
		cleaned = append(cleaned, domain)
	}
	if len(cleaned) == 0 {
		return nil, utils.BadRequest("Enter at least one Allowed Domain.")
	}
	return cleaned, nil
}

// Allows reports whether a request with this Origin header, empty when it has
// none, comes from an Allowed Domain.
func (api *MockAPI) Allows(origin string) bool {
	domain := ""
	if parsed, err := url.Parse(origin); err == nil && (parsed.Scheme == "http" || parsed.Scheme == "https") {
		domain = strings.ToLower(parsed.Host)
	}
	for _, allowed := range api.AllowedDomains {
		if allowed == "*" || (domain != "" && allowed == domain) {
			return true
		}
	}
	return false
}

// Postgres can't store this character.
func hasNull(text string) bool {
	return strings.ContainsRune(text, 0)
}
