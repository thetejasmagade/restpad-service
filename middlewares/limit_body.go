package middlewares

import (
	"net/http"

	"github.com/gin-gonic/gin"
)

const maxBodyBytes = 100 * 1024

// LimitBody makes reading more of a request body than the limit fail.
func LimitBody() gin.HandlerFunc {
	return func(c *gin.Context) {
		c.Request.Body = http.MaxBytesReader(c.Writer, c.Request.Body, maxBodyBytes)
		c.Next()
	}
}
