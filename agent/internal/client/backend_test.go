package client

import (
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestResolveRegistrationIPUsesConfiguredIP(t *testing.T) {
	ip, err := resolveRegistrationIP("192.168.1.50", func() (string, error) {
		return "10.0.0.5", nil
	})
	if err != nil {
		t.Fatalf("resolveRegistrationIP() unexpected error = %v", err)
	}
	if ip != "192.168.1.50" {
		t.Fatalf("resolveRegistrationIP() = %q, want %q", ip, "192.168.1.50")
	}
}

func TestResolveRegistrationIPRejectsInvalidConfiguredIP(t *testing.T) {
	_, err := resolveRegistrationIP("not-an-ip", func() (string, error) {
		return "10.0.0.5", nil
	})
	if err == nil {
		t.Fatal("resolveRegistrationIP() expected error for invalid configured IP")
	}
}

func TestResolveRegistrationIPUsesAutoDetectedIP(t *testing.T) {
	ip, err := resolveRegistrationIP("", func() (string, error) {
		return "10.0.0.5", nil
	})
	if err != nil {
		t.Fatalf("resolveRegistrationIP() unexpected error = %v", err)
	}
	if ip != "10.0.0.5" {
		t.Fatalf("resolveRegistrationIP() = %q, want %q", ip, "10.0.0.5")
	}
}

func TestResolveRegistrationIPReturnsAutoDetectError(t *testing.T) {
	wantErr := errors.New("no active network interfaces found")
	_, err := resolveRegistrationIP("", func() (string, error) {
		return "", wantErr
	})
	if err == nil {
		t.Fatal("resolveRegistrationIP() expected error")
	}
}

func TestRegisterSendsEnrollmentKeyThenToken(t *testing.T) {
	type seen struct{ auth, key string }
	var requests []seen
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		requests = append(requests, seen{r.Header.Get("Authorization"), r.Header.Get("X-Enrollment-Key")})
		w.WriteHeader(http.StatusCreated)
		_ = json.NewEncoder(w).Encode(RegistrationResponse{AgentID: "agent-1", Token: "tok-1"})
	}))
	defer srv.Close()

	c := NewBackendClient(srv.URL, 18080, "test", "192.168.1.50", "enroll-123")
	if err := c.Register(); err != nil {
		t.Fatalf("first register: %v", err)
	}
	if err := c.Register(); err != nil {
		t.Fatalf("second register: %v", err)
	}

	if len(requests) != 2 {
		t.Fatalf("expected 2 requests, got %d", len(requests))
	}
	if requests[0].auth != "" || requests[0].key != "enroll-123" {
		t.Errorf("first request: got auth=%q key=%q", requests[0].auth, requests[0].key)
	}
	if requests[1].auth != "Bearer tok-1" || requests[1].key != "enroll-123" {
		t.Errorf("second request: got auth=%q key=%q", requests[1].auth, requests[1].key)
	}
	if c.GetToken() != "tok-1" || c.GetAgentID() != "agent-1" {
		t.Errorf("unexpected stored credentials: id=%q token=%q", c.GetAgentID(), c.GetToken())
	}
}

func TestRegisterExplainsMissingEnrollmentKey(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusUnauthorized)
	}))
	defer srv.Close()

	c := NewBackendClient(srv.URL, 18080, "test", "192.168.1.50", "")
	err := c.Register()
	if err == nil || !strings.Contains(err.Error(), "no enrollment key set") {
		t.Fatalf("expected missing-key error, got %v", err)
	}
}
