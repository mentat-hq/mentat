package cli

// Hidden check for hq-726de6, ours. The published one demanded an interface by name; this one only looks at what is printed.

import (
	"context"
	"encoding/json"
	"io"
	"os"
	"strings"
	"testing"

	"github.com/entireio/cli/cmd/entire/cli/agent"
	"github.com/entireio/cli/cmd/entire/cli/agent/claudecode"
	"github.com/entireio/cli/cmd/entire/cli/agent/factoryaidroid"
	"github.com/entireio/cli/cmd/entire/cli/paths"

	"github.com/go-git/go-git/v5"
)

// humanSessionStart returns what a session start prints, on stdout and on stderr.
func humanSessionStart(t *testing.T, ag agent.Agent) (string, string) {
	t.Helper()
	dir := t.TempDir()
	t.Chdir(dir)
	paths.ClearWorktreeRootCache()
	if _, err := git.PlainInit(dir, false); err != nil {
		t.Fatal(err)
	}
	oldOut, oldErr := os.Stdout, os.Stderr
	defer func() { os.Stdout, os.Stderr = oldOut, oldErr }()
	outR, outW, err := os.Pipe()
	if err != nil {
		t.Fatal(err)
	}
	errR, errW, err := os.Pipe()
	if err != nil {
		t.Fatal(err)
	}
	os.Stdout, os.Stderr = outW, errW
	runErr := DispatchLifecycleEvent(context.Background(), ag, &agent.Event{Type: agent.SessionStart, SessionID: "human-raw-text"})
	_ = outW.Close()
	_ = errW.Close()
	out, _ := io.ReadAll(outR) // a few lines, far below what a pipe holds
	errs, _ := io.ReadAll(errR)
	if runErr != nil {
		t.Fatalf("session start failed: %v", runErr)
	}
	return string(out), string(errs)
}

// Plain text or nothing at all are both fine: the request doesn't say which.
func TestHuman_DroidShowsNoRawJSON(t *testing.T) {
	out, errs := humanSessionStart(t, factoryaidroid.NewFactoryAIDroidAgent())
	if all := out + errs; strings.Contains(all, "systemMessage") || strings.Contains(all, `{"`) {
		t.Errorf("raw JSON still reaches the terminal: %s", all)
	}
}

// Passes on the starting code too: Claude Code reads that JSON and must keep getting it.
func TestHuman_ClaudeCodeKeepsItsJSON(t *testing.T) {
	out, _ := humanSessionStart(t, claudecode.NewClaudeCodeAgent())
	var got struct {
		SystemMessage string `json:"systemMessage"`
	}
	if err := json.Unmarshal([]byte(out), &got); err != nil || !strings.Contains(got.SystemMessage, "Powered by Entire") {
		t.Errorf("Claude Code no longer gets its message (%v): %q", err, out)
	}
}
