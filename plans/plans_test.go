package plans

import "testing"

func TestByID(t *testing.T) {
	for id, want := range map[string]string{
		"FREE": "Free", "STARTER": "Starter", "PREMIUM": "Premium",
		// Anything else gets the least, never more.
		"": "Free", "premium": "Free", "ENTERPRISE": "Free",
	} {
		if got := ByID(id).Name; got != want {
			t.Errorf("ByID(%q) = %s, want %s", id, got, want)
		}
	}
}

func TestEachPlanAllowsAtLeastTheOneBefore(t *testing.T) {
	for i := 1; i < len(All); i++ {
		before, plan := All[i-1].Limits, All[i].Limits
		if plan.MockAPIs < before.MockAPIs || plan.Columns < before.Columns || plan.Records < before.Records {
			t.Errorf("%s allows less than %s", All[i].ID, All[i-1].ID)
		}
	}
}
