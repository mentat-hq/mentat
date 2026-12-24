package strategy

// Hidden check for hq-cd4662, ours. It makes two real commits in a row through the program's own hooks, while an agent
// session is active, and compares their ids. It sets no id by hand, so clearing the old id is as good a fix as ignoring it.

import (
	"os"
	"path/filepath"
	"strconv"
	"testing"
	"time"

	"github.com/entireio/cli/cmd/entire/cli/paths"
	"github.com/entireio/cli/cmd/entire/cli/session"
	"github.com/entireio/cli/cmd/entire/cli/trailers"

	"github.com/go-git/go-git/v5"
	"github.com/go-git/go-git/v5/plumbing/object"
	"github.com/stretchr/testify/require"
)

func humanCommit(t *testing.T, s *ManualCommitStrategy, repo *git.Repository, dir string, n int) string {
	t.Helper()
	require.NoError(t, os.WriteFile(filepath.Join(dir, "test.txt"), []byte("change "+strconv.Itoa(n)+"\n"), 0o600))
	wt, err := repo.Worktree()
	require.NoError(t, err)
	_, err = wt.Add("test.txt")
	require.NoError(t, err)

	msgFile := filepath.Join(t.TempDir(), "COMMIT_EDITMSG")
	require.NoError(t, os.WriteFile(msgFile, []byte("commit "+strconv.Itoa(n)+"\n"), 0o600))
	require.NoError(t, s.PrepareCommitMsg(msgFile, ""))
	first, err := os.ReadFile(msgFile)
	require.NoError(t, err)
	require.NoError(t, s.PrepareCommitMsg(msgFile, "")) // git may run the hook again for the same commit
	msg, err := os.ReadFile(msgFile)
	require.NoError(t, err)
	require.Equal(t, string(first), string(msg), "a second run of the hook on the same commit must change nothing")
	cpID, found := trailers.ParseCheckpoint(string(msg))
	require.True(t, found, "commit %d got no checkpoint id", n)

	who := &object.Signature{Name: "Test", Email: "test@test.com", When: time.Now()}
	_, err = wt.Commit(string(msg), &git.CommitOptions{Author: who})
	require.NoError(t, err)
	require.NoError(t, s.PostCommit())
	return cpID.String()
}

func TestHuman_TwoCommitsInARowGetTwoIDs(t *testing.T) {
	t.Setenv("ENTIRE_TEST_TTY", "1") // a person commits: the request says "manual commits"
	dir := t.TempDir()
	t.Chdir(dir)
	paths.ClearRepoRootCache()
	repo, err := git.PlainInit(dir, false)
	require.NoError(t, err)
	require.NoError(t, os.WriteFile(filepath.Join(dir, "test.txt"), []byte("start\n"), 0o600))
	wt, err := repo.Worktree()
	require.NoError(t, err)
	_, err = wt.Add("test.txt")
	require.NoError(t, err)
	_, err = wt.Commit("start", &git.CommitOptions{Author: &object.Signature{Name: "Test", Email: "test@test.com", When: time.Now()}})
	require.NoError(t, err)

	s := &ManualCommitStrategy{}
	const sessionID = "human-two-commits"
	meta := ".entire/metadata/" + sessionID
	require.NoError(t, os.MkdirAll(filepath.Join(dir, meta), 0o750))
	log := `{"type":"human","message":{"content":"test prompt"}}` + "\n" + `{"type":"assistant","message":{"content":"done"}}` + "\n"
	require.NoError(t, os.WriteFile(filepath.Join(dir, meta, paths.TranscriptFileName), []byte(log), 0o600))
	require.NoError(t, s.SaveChanges(SaveContext{
		SessionID: sessionID, ModifiedFiles: []string{}, NewFiles: []string{}, DeletedFiles: []string{},
		MetadataDir: meta, MetadataDirAbs: filepath.Join(dir, meta),
		CommitMessage: "Checkpoint 1", AuthorName: "Test", AuthorEmail: "test@test.com",
	}))
	state, err := s.loadSessionState(sessionID)
	require.NoError(t, err)
	require.NotNil(t, state)
	state.Phase = session.PhaseActive
	require.NoError(t, s.saveSessionState(state))

	one, two := humanCommit(t, s, repo, dir, 1), humanCommit(t, s, repo, dir, 2)
	require.NotEqual(t, one, two, "two commits in a row got the same checkpoint id")
}
