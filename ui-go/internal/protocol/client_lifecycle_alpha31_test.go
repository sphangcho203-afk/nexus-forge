package protocol

import (
	"context"
	"strings"
	"testing"
)

func newLifecycleTestClient() *Client {
	return &Client{
		pending: make(map[uint64]chan callResult),
		events:  make(chan Event, 4),
		errors:  make(chan error, 4),
		done:    make(chan struct{}),
	}
}

func TestAlpha31ClientClosureIsIdempotent(t *testing.T) {
	client := newLifecycleTestClient()
	client.closeDone()
	client.closeDone()
	client.closeEvents()
	client.closeEvents()
}

func TestAlpha31ReadLoopOwnsEventStreamClosure(t *testing.T) {
	client := newLifecycleTestClient()
	client.readLoop(strings.NewReader(""))
	if _, ok := <-client.Events(); ok {
		t.Fatal("event stream remained open after read loop ended")
	}
}

func TestAlpha31CallRefusesStoppedCoreBeforeWriting(t *testing.T) {
	client := newLifecycleTestClient()
	client.closeDone()
	if err := client.Call(context.Background(), "status", map[string]any{}, nil); err == nil {
		t.Fatal("expected stopped core error")
	}
}
