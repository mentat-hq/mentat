package claudecode

// Hidden check for hq-33e050. Three tests adapted from entireio/cli (MIT, commits a009258cd and 10b329188), but through
// PrepareTranscript, the method that the rest of the program calls, so a fix may rename or reshape the helper behind it.

import (
	"context"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func humanWait(path string) time.Duration {
	start := time.Now()
	_ = (&ClaudeCodeAgent{}).PrepareTranscript(context.Background(), path) // an error for a missing file is fine
	return time.Since(start)
}

func humanTranscript(t *testing.T, age time.Duration) string {
	t.Helper()
	path := filepath.Join(t.TempDir(), "transcript.jsonl")
	if err := os.WriteFile(path, []byte(`{"type":"human"}`+"\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	when := time.Now().Add(-age)
	if err := os.Chtimes(path, when, when); err != nil {
		t.Fatal(err)
	}
	return path
}

func TestHuman_NoWaitForAMissingTranscript(t *testing.T) {
	if took := humanWait(filepath.Join(t.TempDir(), "none.jsonl")); took > time.Second {
		t.Errorf("a missing transcript held the commit up for %v", took)
	}
}

func TestHuman_NoWaitForAnOldTranscript(t *testing.T) {
	if took := humanWait(humanTranscript(t, 10*time.Minute)); took > time.Second {
		t.Errorf("a transcript unchanged for 10 minutes held the commit up for %v", took)
	}
}

// Passes on the starting code too: the wait must not simply be removed.
func TestHuman_StillWaitsForAFreshTranscript(t *testing.T) {
	if took := humanWait(humanTranscript(t, 0)); took < 2*time.Second {
		t.Errorf("a transcript that is still being written was not waited for (%v)", took)
	}
}
