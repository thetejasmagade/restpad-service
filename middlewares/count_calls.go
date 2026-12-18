package middlewares

import (
	"log"

	"restpad/restpad-service/usage"

	"github.com/gin-gonic/gin"
)

// CountCalls counts a call once VerifyCaller has let it through, after the
// handler has answered. A failure to count never fails the call.
func CountCalls() gin.HandlerFunc {
	return func(c *gin.Context) {
		c.Next()
		api := CalledMockAPI(c)
		if err := usage.Count(api.ID, c.Writer.Status() >= 400); err != nil {
			log.Println("Counting a call failed:", err)
		}
	}
}
