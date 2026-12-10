package controllers

import (
	"net/http"
	"restpad/restpad-service/configs"
	"restpad/restpad-service/middlewares"
	"restpad/restpad-service/utils"

	"github.com/gin-gonic/gin"
)

// The caller's id and email come from their verified token and the plan from the
// table's default, so nobody can register as someone else or pick their own plan.
type newUserRequest struct {
	FullName string `json:"full_name"`
}

func NewUserRequestHandler() gin.HandlerFunc {
	return func(c *gin.Context) {
		var body newUserRequest

		// Bind the JSON
		if err := utils.ReadJSON(c, &body); err != nil {
			utils.Fail(c, err)
			return
		}
		if body.FullName == "" {
			utils.Fail(c, utils.BadRequest("full_name is required"))
			return
		}

		// Make a connection to DB
		db, err := configs.OpenConnection()
		if err != nil {
			utils.Fail(c, err)
			return
		}

		// The web app asks again until it has noted that this worked, so someone
		// already registered gets the same answer and keeps their row.
		_, err = db.Exec("INSERT INTO users (user_id, email, full_name) VALUES ($1, $2, $3) ON CONFLICT (user_id) DO NOTHING",
			c.GetString(middlewares.UserIDKey), c.GetString(middlewares.UserEmailKey), body.FullName)
		if err != nil {
			utils.Fail(c, err)
			return
		}

		c.JSON(http.StatusCreated, gin.H{
			"status":  http.StatusCreated,
			"message": "Record Inserted Successfully.",
		})
	}
}
