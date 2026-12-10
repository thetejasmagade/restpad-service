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
	FullName string `json:"full_name" binding:"required"`
}

func NewUserRequestHandler() gin.HandlerFunc {
	return func(c *gin.Context) {
		var body newUserRequest

		// Bind the JSON
		if err := c.ShouldBindJSON(&body); err != nil {
			c.JSON(http.StatusBadRequest, gin.H{
				"status":  http.StatusBadRequest,
				"message": "full_name is required",
			})
			return
		}

		// GENERATE insert query
		query, args := utils.BuildInsertQuery(map[string]interface{}{
			"user_id":   c.GetString(middlewares.UserIDKey),
			"email":     c.GetString(middlewares.UserEmailKey),
			"full_name": body.FullName,
		}, "users")

		// Make a connection to DB
		db, err := configs.OpenConnection()
		if err != nil {
			utils.HandleDBError(c, "Internal Server Error")
			return
		}

		// Execute the Query
		res, err := db.Exec(query, args...)
		if err != nil {
			utils.HandleDBError(c, "Internal server error")
			return
		}

		// get RowsAffected
		rowsAffectedCnt, err := res.RowsAffected()
		if err != nil {
			utils.HandleDBError(c, "Internal server error")
			return
		}

		// return response or error if any
		// message := fmt.Sprintf("%d rows affected", rowsAffectedCnt)
		c.JSON(http.StatusCreated, gin.H{
			"status":        http.StatusCreated,
			"message":       "Record Inserted Successfully.",
			"rows_affected": rowsAffectedCnt,
		})
	}
}
