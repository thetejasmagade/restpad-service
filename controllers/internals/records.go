package controllers

import (
	"net/http"

	"restpad/restpad-service/middlewares"
	"restpad/restpad-service/mockapis"
	"restpad/restpad-service/utils"

	"github.com/gin-gonic/gin"
)

func ListRecordsHandler() gin.HandlerFunc {
	return func(c *gin.Context) {
		records, err := middlewares.CalledMockAPI(c).ListRecords(c.Request.URL.Query())
		utils.Answer(c, http.StatusOK, records, err)
	}
}

func GetRecordHandler() gin.HandlerFunc {
	return func(c *gin.Context) {
		record, err := middlewares.CalledMockAPI(c).GetRecord(c.Param("record_id"))
		utils.Answer(c, http.StatusOK, record, err)
	}
}

func CreateRecordHandler() gin.HandlerFunc {
	return func(c *gin.Context) {
		var fields mockapis.Fields
		if err := utils.ReadJSON(c, &fields); err != nil {
			utils.Fail(c, err)
			return
		}
		record, err := middlewares.CalledMockAPI(c).CreateRecord(fields)
		utils.Answer(c, http.StatusCreated, record, err)
	}
}

func ReplaceRecordHandler() gin.HandlerFunc {
	return func(c *gin.Context) {
		var fields mockapis.Fields
		if err := utils.ReadJSON(c, &fields); err != nil {
			utils.Fail(c, err)
			return
		}
		record, err := middlewares.CalledMockAPI(c).ReplaceRecord(c.Param("record_id"), fields)
		utils.Answer(c, http.StatusOK, record, err)
	}
}

func UpdateRecordHandler() gin.HandlerFunc {
	return func(c *gin.Context) {
		var fields mockapis.Fields
		if err := utils.ReadJSON(c, &fields); err != nil {
			utils.Fail(c, err)
			return
		}
		record, err := middlewares.CalledMockAPI(c).UpdateRecord(c.Param("record_id"), fields)
		utils.Answer(c, http.StatusOK, record, err)
	}
}

func DeleteRecordHandler() gin.HandlerFunc {
	return func(c *gin.Context) {
		err := middlewares.CalledMockAPI(c).DeleteRecord(c.Param("record_id"))
		utils.Answer(c, http.StatusOK, nil, err)
	}
}
