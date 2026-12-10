package services

import (
	"bytes"
	"encoding/json"
	"fmt"
	"net/http"
	"strings"
	"sync"
	"time"

	"maizap/internal/apperr"
	"maizap/internal/models"
)

type FastAPIAuthenticator struct {
	baseURL string
	users   *UserService
	client  *http.Client
	now     func() time.Time
	mu      sync.Mutex
	revoked map[string]time.Time
}

func NewFastAPIAuthenticator(baseURL string, users *UserService, now func() time.Time) *FastAPIAuthenticator {
	if now == nil {
		now = time.Now
	}
	return &FastAPIAuthenticator{
		baseURL: strings.TrimRight(strings.TrimSpace(baseURL), "/"),
		users:   users,
		client:  &http.Client{Timeout: 5 * time.Second},
		now:     now,
		revoked: make(map[string]time.Time),
	}
}

type fastAPIRegisterPayload struct {
	Username string `json:"username"`
	Password string `json:"password"`
	Email    string `json:"email"`
	FullName string `json:"full_name"`
	Sede     string `json:"sede"`
}

type fastAPILoginPayload struct {
	Username string `json:"username"`
	Password string `json:"password"`
}

type fastAPITokenResponse struct {
	AccessToken string `json:"access_token"`
	ExpiresIn   int    `json:"expires_in"`
	User        struct {
		Username string `json:"username"`
		Email    string `json:"email"`
		FullName string `json:"full_name"`
		Role     string `json:"role"`
		Sede     string `json:"sede"`
		Active   bool   `json:"active"`
	} `json:"user"`
}

type fastAPIValidateResponse struct {
	Valid    bool   `json:"valid"`
	Username string `json:"username"`
	Role     string `json:"role"`
	Sede     string `json:"sede"`
}

type fastAPIErrorDetail struct {
	Detail any `json:"detail"`
}

func (f *FastAPIAuthenticator) RegisterRemote(name, email, password, site string) error {
	if strings.TrimSpace(password) == "" {
		return apperr.New(apperr.Validation, "la contraseña es requerida para registrar la cuenta")
	}
	sede := "Sede A"
	if strings.EqualFold(strings.TrimSpace(site), "sede b") || strings.EqualFold(strings.TrimSpace(site), "b") {
		sede = "Sede B"
	}
	username := normalizeUsernameFromEmail(email)
	payload := fastAPIRegisterPayload{
		Username: username,
		Password: password,
		Email:    strings.TrimSpace(strings.ToLower(email)),
		FullName: strings.TrimSpace(name),
		Sede:     sede,
	}
	body, err := json.Marshal(payload)
	if err != nil {
		return apperr.Wrap(apperr.Internal, "no se pudo serializar la solicitud de registro", err)
	}

	req, err := http.NewRequest(http.MethodPost, f.baseURL+"/auth/register", bytes.NewReader(body))
	if err != nil {
		return apperr.Wrap(apperr.Internal, "error construyendo solicitud al servicio de autenticación", err)
	}
	req.Header.Set("Content-Type", "application/json")

	resp, err := f.client.Do(req)
	if err != nil {
		return apperr.Wrap(apperr.Internal, "servicio de autenticación (FastAPI) no disponible", err)
	}
	defer resp.Body.Close()

	if resp.StatusCode == http.StatusCreated {
		return nil
	}
	return mapFastAPIError(resp)
}

func (f *FastAPIAuthenticator) Authenticate(email string) (*models.Session, *models.User, error) {
	return f.AuthenticateWithPassword(email, "")
}

func (f *FastAPIAuthenticator) AuthenticateWithPassword(identifier, password string) (*models.Session, *models.User, error) {
	identifier = strings.TrimSpace(identifier)
	if identifier == "" || strings.TrimSpace(password) == "" {
		return nil, nil, apperr.New(apperr.Unauthorized, "debe ingresar usuario/correo y contraseña")
	}

	payload := fastAPILoginPayload{
		Username: identifier,
		Password: password,
	}
	body, err := json.Marshal(payload)
	if err != nil {
		return nil, nil, apperr.Wrap(apperr.Internal, "error serializando credenciales", err)
	}

	req, err := http.NewRequest(http.MethodPost, f.baseURL+"/auth/login", bytes.NewReader(body))
	if err != nil {
		return nil, nil, apperr.Wrap(apperr.Internal, "error creando solicitud de login", err)
	}
	req.Header.Set("Content-Type", "application/json")

	resp, err := f.client.Do(req)
	if err != nil {
		return nil, nil, apperr.Wrap(apperr.Internal, "servicio de autenticación (FastAPI) no disponible", err)
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		return nil, nil, mapFastAPIError(resp)
	}

	var tokenResp fastAPITokenResponse
	if err := json.NewDecoder(resp.Body).Decode(&tokenResp); err != nil {
		return nil, nil, apperr.Wrap(apperr.Internal, "respuesta inválida del servicio de autenticación", err)
	}

	user, err := f.ensureLocalMailboxUser(tokenResp.User.Email, tokenResp.User.FullName, tokenResp.User.Sede)
	if err != nil {
		return nil, nil, err
	}
	if !user.IsActive() {
		return nil, nil, apperr.New(apperr.Forbidden, "la cuenta está desactivada; contacte al administrador")
	}

	ttl := time.Duration(tokenResp.ExpiresIn) * time.Second
	if ttl < time.Minute {
		ttl = 30 * time.Minute
	}
	session, err := models.NewSession(tokenResp.AccessToken, user.ID(), f.now(), ttl)
	if err != nil {
		return nil, nil, err
	}
	return session, user, nil
}

func (f *FastAPIAuthenticator) Validate(token string) (*models.Session, error) {
	token = strings.TrimSpace(token)
	if token == "" {
		return nil, apperr.New(apperr.Unauthorized, "debe identificarse para realizar esta operación")
	}

	f.mu.Lock()
	if _, wasRevoked := f.revoked[token]; wasRevoked {
		f.mu.Unlock()
		return nil, apperr.New(apperr.Unauthorized, "la sesión ya fue cerrada; identifíquese de nuevo")
	}
	f.mu.Unlock()

	req, err := http.NewRequest(http.MethodGet, f.baseURL+"/auth/validate", nil)
	if err != nil {
		return nil, apperr.Wrap(apperr.Internal, "error preparando validación de sesión", err)
	}
	req.Header.Set("Authorization", "Bearer "+token)

	resp, err := f.client.Do(req)
	if err != nil {
		return nil, apperr.Wrap(apperr.Internal, "servicio de autenticación (FastAPI) no disponible", err)
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		return nil, mapFastAPIError(resp)
	}

	var valResp fastAPIValidateResponse
	if err := json.NewDecoder(resp.Body).Decode(&valResp); err != nil || !valResp.Valid {
		return nil, apperr.New(apperr.Unauthorized, "sesión inválida o expirada")
	}

	user, err := f.findUserByUsernameOrEmail(valResp.Username, valResp.Sede)
	if err != nil {
		return nil, err
	}
	return models.NewSession(token, user.ID(), f.now(), 30*time.Minute)
}

func (f *FastAPIAuthenticator) Revoke(token string) error {
	token = strings.TrimSpace(token)
	if token == "" {
		return apperr.New(apperr.Unauthorized, "token vacío")
	}
	f.mu.Lock()
	f.revoked[token] = f.now()
	f.mu.Unlock()
	return nil
}

func (f *FastAPIAuthenticator) ensureLocalMailboxUser(email, fullName, sede string) (*models.User, error) {
	cleanEmail := strings.TrimSpace(strings.ToLower(email))
	if user, err := f.users.ByEmail(cleanEmail); err == nil {
		return user, nil
	}
	if fullName == "" {
		fullName = normalizeUsernameFromEmail(cleanEmail)
	}
	site := "A"
	if strings.EqualFold(strings.TrimSpace(sede), "sede b") || strings.EqualFold(strings.TrimSpace(sede), "b") {
		site = "B"
	}
	return f.users.Register(RegisterInput{
		Name:  fullName,
		Email: cleanEmail,
		Site:  site,
		Area:  "Operaciones",
	})
}

func (f *FastAPIAuthenticator) findUserByUsernameOrEmail(username, sede string) (*models.User, error) {
	clean := strings.ToLower(strings.TrimSpace(username))
	if strings.Contains(clean, "@") {
		return f.ensureLocalMailboxUser(clean, clean, sede)
	}
	if allUsers, err := f.users.List(); err == nil {
		for _, u := range allUsers {
			if normalizeUsernameFromEmail(u.Email()) == clean {
				return u, nil
			}
		}
	}
	email := clean + "@maizap.com"
	return f.ensureLocalMailboxUser(email, clean, sede)
}

func normalizeUsernameFromEmail(email string) string {
	clean := strings.TrimSpace(strings.ToLower(email))
	if before, _, ok := strings.Cut(clean, "@"); ok && before != "" {
		return before
	}
	return clean
}

func mapFastAPIError(resp *http.Response) error {
	var errBody fastAPIErrorDetail
	_ = json.NewDecoder(resp.Body).Decode(&errBody)
	msg := fmt.Sprintf("rechazado por servicio de autenticación (HTTP %d)", resp.StatusCode)
	switch d := errBody.Detail.(type) {
	case string:
		if strings.TrimSpace(d) != "" {
			msg = d
		}
	case []any:
		var parts []string
		for _, item := range d {
			if m, ok := item.(map[string]any); ok {
				if rawMsg, ok := m["msg"].(string); ok {
					clean := strings.TrimPrefix(rawMsg, "Value error, ")
					parts = append(parts, clean)
				}
			}
		}
		if len(parts) > 0 {
			msg = strings.Join(parts, "; ")
		}
	}
	switch resp.StatusCode {
	case http.StatusUnauthorized:
		return apperr.New(apperr.Unauthorized, msg)
	case http.StatusForbidden:
		return apperr.New(apperr.Forbidden, msg)
	case http.StatusConflict:
		return apperr.New(apperr.Conflict, msg)
	case http.StatusBadRequest, http.StatusUnprocessableEntity:
		return apperr.New(apperr.Validation, msg)
	default:
		return apperr.New(apperr.Internal, msg)
	}
}
