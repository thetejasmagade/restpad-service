package controllers

import (
	"net/http"

	"restpad/restpad-service/configs"
	"restpad/restpad-service/middlewares"
	"restpad/restpad-service/plans"
	"restpad/restpad-service/utils"

	"github.com/gin-gonic/gin"
)

// PlanHandler answers with the caller's plan and every plan there is, so the
// web app never needs its own copy of the limits.
func PlanHandler() gin.HandlerFunc {
	return func(c *gin.Context) {
		db, err := configs.OpenConnection()
		if err != nil {
			utils.Fail(c, err)
			return
		}
		plan, err := plans.Of(db, c.GetString(middlewares.UserIDKey))
		utils.Answer(c, http.StatusOK, gin.H{"current": plan.ID, "plans": plans.All}, err)
	}
}
