package configs

import "os"

func goDotEnvVariable(key string) string {

	// main.go loads .env when there is one. On Render the variables are
	// already set in the environment.
	return os.Getenv(key)
}
