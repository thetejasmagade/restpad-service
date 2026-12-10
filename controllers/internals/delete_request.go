package controllers

import (
	"net/http"
	"restpad/restpad-service/configs"
	"restpad/restpad-service/utils"

	"github.com/gin-gonic/gin"
)

func DeleteRequestHandler() gin.HandlerFunc {
	return func(c *gin.Context) {
		// var data map[string]interface{}

		// Bind the JSON
		// if err := c.BindJSON(&data); err != nil {
		// 	c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		// 	return
		// }

		// GENERATE Delete query
		query, args := utils.BuildDeleteQuery(c.Param("cond_id"))

		// Make a connection to DB
		db, err := configs.OpenConnection()
		if err != nil {
			utils.HandleDBError(c, "Internal Server Error")
			return
		}

		// Execute the Query
		res, err := db.Exec(query, args...)
		if err != nil {
			c.JSON(http.StatusBadRequest, gin.H{
				"status":  "error",
				"message": "Something went wrong",
			})
			return
		}

		// get RowsAffected
		rowsAffectedCnt, err := res.RowsAffected()
		if err != nil {
			c.JSON(http.StatusBadRequest, gin.H{
				"status":  "error",
				"message": "Something went wrong",
			})
			return
		}

		// return response or error if any
		// message := fmt.Sprintf("%d rows affected", rowsAffectedCnt)
		c.JSON(http.StatusOK, gin.H{
			"status":        http.StatusOK,
			"message":       "Record Deleted Successfully.",
			"rows_affected": rowsAffectedCnt,
		})
	}
}
