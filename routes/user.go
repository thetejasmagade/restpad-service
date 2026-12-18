package routes

import (
	controllers "restpad/restpad-service/controllers/internals"
	"restpad/restpad-service/middlewares"

	"github.com/gin-gonic/gin"
)

// UserRouter registers the public addresses of every Mock API.
func UserRouter(router *gin.Engine) {
	user := router.Group("/:id")
	user.Use(middlewares.VerifyCaller(), middlewares.CountCalls())
	for _, slash := range []string{"", "/"} {
		user.GET("/data"+slash, controllers.ListRecordsHandler())
		user.POST("/data"+slash, controllers.CreateRecordHandler())
		user.GET("/data/:record_id"+slash, controllers.GetRecordHandler())
		user.PUT("/data/:record_id"+slash, controllers.ReplaceRecordHandler())
		user.PATCH("/data/:record_id"+slash, controllers.UpdateRecordHandler())
		user.DELETE("/data/:record_id"+slash, controllers.DeleteRecordHandler())
	}
}
