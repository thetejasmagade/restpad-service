package middlewares

import (
	"crypto/subtle"
	"net/http"

	"restpad/restpad-service/mockapis"
	"restpad/restpad-service/utils"

	"github.com/gin-gonic/gin"
)

const (
	apiKeyHeader = "x-api-key"
	// Where VerifyCaller leaves the Mock API for handlers.
	foundMockAPI = "mock_api"
)

// VerifyCaller finds the Mock API in the URL and checks that the caller has its
// API Key and calls from an Allowed Domain.
func VerifyCaller() gin.HandlerFunc {
	return func(c *gin.Context) {
		key := c.GetHeader(apiKeyHeader)
		// Gin logs a request's headers if a handler panics.
		c.Request.Header.Del(apiKeyHeader)

		api, err := mockapis.Find(c.Param("id"))
		if err != nil {
			utils.Fail(c, err)
			return
		}
		if key == "" {
			refuse(c, http.StatusUnauthorized, "Send this Mock API's API Key in the x-api-key header.")
			return
		}
		if subtle.ConstantTimeCompare([]byte(key), []byte(api.APIKey)) != 1 {
			refuse(c, http.StatusUnauthorized, "This API Key is wrong or was replaced by a new one.")
			return
		}
		if !api.Allows(c.GetHeader("Origin")) {
			refuse(c, http.StatusForbidden, "This Mock API doesn't accept requests from this domain. Its owner can add it to the Allowed Domains.")
			return
		}
		c.Set(foundMockAPI, api)
		c.Next()
	}
}

// CalledMockAPI returns the Mock API that VerifyCaller found.
func CalledMockAPI(c *gin.Context) *mockapis.MockAPI {
	return c.MustGet(foundMockAPI).(*mockapis.MockAPI)
}
