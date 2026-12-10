package controllers

import (
	"net/http"

	"restpad/restpad-service/middlewares"
	"restpad/restpad-service/mockapis"
	"restpad/restpad-service/utils"

	"github.com/gin-gonic/gin"
)

func CreateMockAPIHandler() gin.HandlerFunc {
	return func(c *gin.Context) {
		var body struct {
			Name           string            `json:"name"`
			AllowedDomains []string          `json:"allowed_domains"`
			Columns        []mockapis.Column `json:"columns"`
			Records        []mockapis.Fields `json:"records"`
		}
		if err := utils.ReadJSON(c, &body); err != nil {
			utils.Fail(c, err)
			return
		}
		api, err := mockapis.Create(c.GetString(middlewares.UserIDKey),
			body.Name, body.AllowedDomains, body.Columns, body.Records)
		utils.Answer(c, http.StatusCreated, api, err)
	}
}

func ListMockAPIsHandler() gin.HandlerFunc {
	return func(c *gin.Context) {
		apis, err := mockapis.List(c.GetString(middlewares.UserIDKey))
		utils.Answer(c, http.StatusOK, apis, err)
	}
}

func GetMockAPIHandler() gin.HandlerFunc {
	return func(c *gin.Context) {
		api, err := mockapis.Get(c.GetString(middlewares.UserIDKey), c.Param("id"))
		utils.Answer(c, http.StatusOK, api, err)
	}
}

func UpdateMockAPIHandler() gin.HandlerFunc {
	return func(c *gin.Context) {
		var body struct {
			Name           *string   `json:"name"`
			AllowedDomains *[]string `json:"allowed_domains"`
		}
		if err := utils.ReadJSON(c, &body); err != nil {
			utils.Fail(c, err)
			return
		}
		api, err := mockapis.Update(c.GetString(middlewares.UserIDKey), c.Param("id"),
			body.Name, body.AllowedDomains)
		utils.Answer(c, http.StatusOK, api, err)
	}
}

func RegenerateAPIKeyHandler() gin.HandlerFunc {
	return func(c *gin.Context) {
		api, err := mockapis.RegenerateKey(c.GetString(middlewares.UserIDKey), c.Param("id"))
		utils.Answer(c, http.StatusOK, api, err)
	}
}

func DeleteMockAPIHandler() gin.HandlerFunc {
	return func(c *gin.Context) {
		err := mockapis.Delete(c.GetString(middlewares.UserIDKey), c.Param("id"))
		utils.Answer(c, http.StatusOK, nil, err)
	}
}
