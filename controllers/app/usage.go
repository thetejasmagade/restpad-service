package controllers

import (
	"net/http"

	"restpad/restpad-service/middlewares"
	"restpad/restpad-service/usage"
	"restpad/restpad-service/utils"

	"github.com/gin-gonic/gin"
)

// UsageHandler answers with the calls to the caller's Mock APIs over the last
// usage.Days days.
func UsageHandler() gin.HandlerFunc {
	return func(c *gin.Context) {
		report, err := usage.For(c.GetString(middlewares.UserIDKey))
		utils.Answer(c, http.StatusOK, report, err)
	}
}
