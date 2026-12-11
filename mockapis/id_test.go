package mockapis

import "testing"

func TestNewIDIsShortAndAccepted(t *testing.T) {
	seen := map[string]bool{}
	for i := 0; i < 1000; i++ {
		id, err := newID()
		if err != nil {
			t.Fatal(err)
		}
		if len(id) != idLength || !idPattern.MatchString(id) {
			t.Fatalf("newID() = %q, want %d lowercase letters or digits", id, idLength)
		}
		seen[id] = true
	}
	if len(seen) < 990 {
		t.Fatalf("only %d different ids in 1000 draws", len(seen))
	}
}

func TestIDPattern(t *testing.T) {
	for _, id := range []string{"a1b2c", "00000", "d13492961bfceeec32b0caa84a400d1c"} {
		if !idPattern.MatchString(id) {
			t.Errorf("%q is refused, want accepted", id)
		}
	}
	for _, id := range []string{"", "a1b2", "a1b2c3", "A1B2C", "a1-2c", "a1b2c\x00", "d13492961bfceeec32b0caa84a400d1z"} {
		if idPattern.MatchString(id) {
			t.Errorf("%q is accepted, want refused", id)
		}
	}
}
