package main

import (
	"bytes"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestReplayMakesOneRequestPerRowAndPreservesBytes(t *testing.T) {
	count := 0
	s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != "POST" || r.Header.Get("Content-Type") != "application/json" {
			t.Error("unexpected request")
		}
		count++
		fmt.Fprintf(w, `{"accepted":%d}`, count)
	}))
	defer s.Close()
	var out bytes.Buffer
	if err := replay(strings.NewReader(fixture), &out, s.URL, s.Client()); err != nil {
		t.Fatal(err)
	}
	if count != 3 || out.String() != "{\"accepted\":1}\n{\"accepted\":2}\n{\"accepted\":3}\n" {
		t.Fatal(count, out.String())
	}
}
func TestStopsAtMalformedRow(t *testing.T) {
	err := replay(strings.NewReader("bad json"), &bytes.Buffer{}, "unused", nil)
	if err == nil || !strings.Contains(err.Error(), "invalid JSON") {
		t.Fatal(err)
	}
}
func TestConflictStops(t *testing.T) {
	s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { http.Error(w, "event id collision", 409) }))
	defer s.Close()
	err := replay(strings.NewReader(fixture), &bytes.Buffer{}, s.URL, s.Client())
	if err == nil || !strings.Contains(err.Error(), "409") {
		t.Fatal(err)
	}
}
