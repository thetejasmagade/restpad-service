package utils

import (
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"net/http"

	"github.com/gin-gonic/gin"
)

// RequestError is a problem the caller can be told about.
type RequestError struct {
	Status  int
	Message string
}

func (e *RequestError) Error() string { return e.Message }

// BadRequest makes a 400 RequestError.
func BadRequest(format string, args ...interface{}) error {
	return &RequestError{http.StatusBadRequest, fmt.Sprintf(format, args...)}
}

// Answer sends data with this status, or the reason there is none.
func Answer(c *gin.Context, status int, data interface{}, err error) {
	if err != nil {
		Fail(c, err)
		return
	}
	c.JSON(status, gin.H{"status": "success", "data": data})
}

// Fail answers with err's message when it is a RequestError. Any other error is
// logged and hidden from the caller.
func Fail(c *gin.Context, err error) {
	var requestErr *RequestError
	if !errors.As(err, &requestErr) {
		log.Println("Error handling a request:", err)
		requestErr = &RequestError{http.StatusInternalServerError, "Something went wrong. Please try again."}
	}
	c.AbortWithStatusJSON(requestErr.Status, gin.H{"status": "error", "message": requestErr.Message})
}

// ReadJSON reads the whole request body into target.
func ReadJSON(c *gin.Context, target interface{}) error {
	body, err := io.ReadAll(c.Request.Body)
	var tooLarge *http.MaxBytesError
	if errors.As(err, &tooLarge) {
		return &RequestError{
			http.StatusRequestEntityTooLarge,
			fmt.Sprintf("A request can be at most %d KB.", tooLarge.Limit/1024),
		}
	}
	if err != nil {
		return BadRequest("The request body couldn't be read.")
	}

	err = json.Unmarshal(body, target)
	var wrongType *json.UnmarshalTypeError
	if errors.As(err, &wrongType) {
		if wrongType.Field != "" {
			return BadRequest("%q has the wrong type in the JSON body.", wrongType.Field)
		}
		return BadRequest("The request body must be a JSON object.")
	}
	if err != nil {
		return BadRequest("The request body isn't valid JSON.")
	}
	return nil
}
