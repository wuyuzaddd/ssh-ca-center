// Package contract defines the language-level data models for the SSH short-lived
// certificate and audit contract.
//
// These types are transport definitions only: they intentionally contain no
// routing, database, KMS or HTTP handler logic. JSON tags are normative and
// follow api/openapi.yaml plus schemas/*.schema.json.
//
// Design constraints encoded by the contract:
//   - Device UUIDs are API/audit metadata only; they never appear in Principals.
//   - ConnectionMode DIRECT has no TransportHop_* fields.
//   - ConnectionMode VIA_TRANSPORT_HOP requires TransportHop_UUID/Hostname/IP.
//   - AuditContext member names deliberately keep the canonical PascalCase /
//     underscore spelling used by the audit data dictionary.
package contract

import "time"

// ConnectionMode distinguishes a direct headless connection from a Windows
// connection that traverses a headless jump host.
type ConnectionMode string

const (
	ConnectionModeDirect          ConnectionMode = "DIRECT"
	ConnectionModeViaTransportHop ConnectionMode = "VIA_TRANSPORT_HOP"
)

// AppContextSource records how App_Context was obtained.
type AppContextSource string

const (
	AppContextSourceDeclared    AppContextSource = "DECLARED"
	AppContextSourceProcessTree AppContextSource = "PROCESS_TREE"
	AppContextSourceUnavailable AppContextSource = "UNAVAILABLE"
)

// Platform identifies the initiator platform for audit/UI purposes.
type Platform string

const (
	PlatformLinux   Platform = "LINUX"
	PlatformWindows Platform = "WINDOWS"
	PlatformMacOS   Platform = "MACOS"
	PlatformOther   Platform = "OTHER"
)

// SubjectType distinguishes a human from a workload.
type SubjectType string

const (
	SubjectTypeHuman   SubjectType = "HUMAN"
	SubjectTypeService SubjectType = "SERVICE"
)

// ClientType is the registered client capability. Only GUI clients are
// approval-capable; Linux headless clients are not.
type ClientType string

const (
	ClientTypeWindowsGUI    ClientType = "WINDOWS_GUI"
	ClientTypeLinuxGUI      ClientType = "LINUX_GUI"
	ClientTypeLinuxHeadless ClientType = "LINUX_HEADLESS"
	ClientTypeAndroidGUI    ClientType = "ANDROID_GUI"
)

// RequestStatus is the certificate request lifecycle state.
type RequestStatus string

const (
	RequestStatusPending   RequestStatus = "PENDING"
	RequestStatusApproved  RequestStatus = "APPROVED"
	RequestStatusIssued    RequestStatus = "ISSUED"
	RequestStatusDenied    RequestStatus = "DENIED"
	RequestStatusExpired   RequestStatus = "EXPIRED"
	RequestStatusCancelled RequestStatus = "CANCELLED"
	RequestStatusFailed    RequestStatus = "FAILED"
)

// ApprovalDecision is the human decision submitted by bwssh.
type ApprovalDecision string

const (
	ApprovalDecisionApprove ApprovalDecision = "APPROVE"
	ApprovalDecisionDeny    ApprovalDecision = "DENY"
)

// CertificatePurpose distinguishes a normal short-lived certificate from a
// pre-issued offline BreakGlass cache certificate.
type CertificatePurpose string

const (
	CertificatePurposeStandard        CertificatePurpose = "STANDARD"
	CertificatePurposeBreakGlassCache CertificatePurpose = "BREAK_GLASS_CACHE"
)

// AttestationSigner identifies the component that signed a request payload.
// TRANSPORT_HOP_AGENT is the v1 name; the legacy Forwarder term is not used.
type AttestationSigner string

const (
	AttestationSignerWindowsAgent      AttestationSigner = "WINDOWS_AGENT"
	AttestationSignerTransportHopAgent AttestationSigner = "TRANSPORT_HOP_AGENT"
	AttestationSignerCLI               AttestationSigner = "CLI"
)

// RequestOrigin records which component triggered an audited state change.
type RequestOrigin string

const (
	RequestOriginCLI             RequestOrigin = "CLI"
	RequestOriginWindowsApproval RequestOrigin = "WINDOWS_APPROVAL"
	RequestOriginSystem          RequestOrigin = "SYSTEM"
	RequestOriginBreakGlass      RequestOrigin = "BREAK_GLASS"
)

// PolicyDecision is the outcome reported by the policy provider.
type PolicyDecision string

const (
	PolicyDecisionAllow PolicyDecision = "ALLOW"
	PolicyDecisionDeny  PolicyDecision = "DENY"
)

// AuthMethod is the authentication method used for a human approval.
type AuthMethod string

const (
	AuthMethodWindowsHello AuthMethod = "WINDOWS_HELLO"
	AuthMethodFIDO2        AuthMethod = "FIDO2"
	AuthMethodTPM          AuthMethod = "TPM"
	AuthMethodPassword     AuthMethod = "PASSWORD"
	AuthMethodSSO          AuthMethod = "SSO"
	AuthMethodLocalGrant   AuthMethod = "LOCAL_GRANT"
)

// GrantType identifies the type of local grant recorded in AuditEvent.
type GrantType string

const (
	GrantTypeLocalGrant GrantType = "LOCAL_GRANT"
)

// DeviceLifecycleEventType identifies device lifecycle stream events. These are
// stored separately from certificate AuditEvent.
type DeviceLifecycleEventType string

const (
	DeviceLifecycleEventDeviceEnrolled            DeviceLifecycleEventType = "DEVICE_ENROLLED"
	DeviceLifecycleEventDeviceRevoked             DeviceLifecycleEventType = "DEVICE_REVOKED"
	DeviceLifecycleEventApprovalCapabilityRevoked DeviceLifecycleEventType = "APPROVAL_CAPABILITY_REVOKED"
)

// CAKeyStatus controls whether a CA key may sign and whether its certificates
// are still accepted by target hosts.
type CAKeyStatus string

const (
	CAKeyStatusActive     CAKeyStatus = "ACTIVE"
	CAKeyStatusDeprecated CAKeyStatus = "DEPRECATED"
	CAKeyStatusRevoked    CAKeyStatus = "REVOKED"
)

// RiskLevel is the severity rendered by the approval UI.
type RiskLevel string

const (
	RiskLevelLow      RiskLevel = "LOW"
	RiskLevelMedium   RiskLevel = "MEDIUM"
	RiskLevelHigh     RiskLevel = "HIGH"
	RiskLevelCritical RiskLevel = "CRITICAL"
)

// RiskFlag is a machine-readable risk indicator.
type RiskFlag string

const (
	RiskFlagAppContextUnavailable RiskFlag = "APP_CONTEXT_UNAVAILABLE"
	RiskFlagUnknownAppContext     RiskFlag = "UNKNOWN_APP_CONTEXT"
	RiskFlagFirstSeenTarget       RiskFlag = "FIRST_SEEN_TARGET"
	RiskFlagSourceIPMismatch      RiskFlag = "SOURCE_IP_MISMATCH"
	RiskFlagIPAmbiguous           RiskFlag = "IP_AMBIGUOUS"
	RiskFlagTTLAbovePolicyDefault RiskFlag = "TTL_ABOVE_POLICY_DEFAULT"
	RiskFlagAttestationMissing    RiskFlag = "ATTESTATION_MISSING"
	RiskFlagPublicKeyReused       RiskFlag = "PUBLIC_KEY_REUSED"
	RiskFlagUnusualTimeOfDay      RiskFlag = "UNUSUAL_TIME_OF_DAY"
)

// PublicKeyAlgorithm is the accepted OpenSSH public key algorithm.
type PublicKeyAlgorithm string

const (
	PublicKeyAlgorithmEd25519    PublicKeyAlgorithm = "ssh-ed25519"
	PublicKeyAlgorithmECDSA256   PublicKeyAlgorithm = "ecdsa-sha2-nistp256"
	PublicKeyAlgorithmSKEd25519  PublicKeyAlgorithm = "sk-ssh-ed25519@openssh.com"
	PublicKeyAlgorithmSKECDSA256 PublicKeyAlgorithm = "sk-ecdsa-sha2-nistp256@openssh.com"
)

// EventType is the immutable audit record type.
type EventType string

const (
	EventTypeRequestReceived       EventType = "REQUEST_RECEIVED"
	EventTypeApprovalGranted       EventType = "APPROVAL_GRANTED"
	EventTypeApprovalDenied        EventType = "APPROVAL_DENIED"
	EventTypeApprovalRoutingDenied EventType = "APPROVAL_ROUTING_DENIED"
	EventTypeCertificateIssued     EventType = "CERTIFICATE_ISSUED"
	EventTypeIssuanceFailed        EventType = "ISSUANCE_FAILED"
	EventTypeRequestExpired        EventType = "REQUEST_EXPIRED"
	EventTypeRequestCancelled      EventType = "REQUEST_CANCELLED"
	EventTypeCertificateRevoked    EventType = "CERTIFICATE_REVOKED"
	EventTypeBreakGlassActivation  EventType = "BREAK_GLASS_ACTIVATION"
)

// BreakGlassEntitlementStatus is the time-derived state of an entitlement.
// REVOKED takes priority whenever revoked_at is non-null.
type BreakGlassEntitlementStatus string

const (
	BreakGlassEntitlementStatusScheduled BreakGlassEntitlementStatus = "SCHEDULED"
	BreakGlassEntitlementStatusActive    BreakGlassEntitlementStatus = "ACTIVE"
	BreakGlassEntitlementStatusExpired   BreakGlassEntitlementStatus = "EXPIRED"
	BreakGlassEntitlementStatusRevoked   BreakGlassEntitlementStatus = "REVOKED"
)

// ActivationResult is the outcome of a BREAK_GLASS_ACTIVATION event.
type ActivationResult string

const (
	ActivationResultSucceeded ActivationResult = "SUCCEEDED"
	ActivationResultFailed    ActivationResult = "FAILED"
)

// ActivationMode is the offline activation mode for BreakGlass cache use.
type ActivationMode string

const (
	ActivationModeOffline ActivationMode = "OFFLINE"
)

// EntitlementID is the opaque server-generated BreakGlass entitlement ID
// (1-128 characters from [A-Za-z0-9._:-], typically a UUID).
type EntitlementID string

// ---------------------------------------------------------------- common ----

// DeviceRef is an endpoint identity. DeviceUUID is audit metadata and MUST NOT
// be copied into a certificate principal.
type DeviceRef struct {
	DeviceUUID      UUID       `json:"device_uuid"`
	Hostname        string     `json:"hostname"`
	IP              string     `json:"ip"`
	Platform        Platform   `json:"platform,omitempty"`
	ClientType      ClientType `json:"client_type,omitempty"`
	ApprovalCapable bool       `json:"approval_capable,omitempty"`
}

// SubjectRef is the human/workload behind a request. SubjectUUID is stable
// (IdP subject/object ID or CA-local account UUID), never a device UUID.
type SubjectRef struct {
	SubjectUUID      UUID        `json:"subject_uuid"`
	SubjectAccount   string      `json:"subject_account"`
	SubjectType      SubjectType `json:"subject_type"`
	DisplayName      string      `json:"display_name,omitempty"`
	OwnerSubjectUUID *UUID       `json:"owner_subject_uuid,omitempty"`
}

// Attestation optionally binds initiator identity and App_Context to a nonce.
// Signature is base64; PayloadSHA256 is lowercase hex.
type Attestation struct {
	Signer        AttestationSigner `json:"signer"`
	KeyID         string            `json:"key_id,omitempty"`
	Signature     string            `json:"signature"`
	SignedAt      time.Time         `json:"signed_at"`
	Nonce         string            `json:"nonce"`
	PayloadSHA256 string            `json:"payload_sha256"`
}

// IPResolution records how declared and observed IP values were reconciled.
type IPResolution string

const (
	IPResolutionMatch                          IPResolution = "MATCH"
	IPResolutionObservedPublicOverPrivate      IPResolution = "OBSERVED_PUBLIC_OVER_PRIVATE"
	IPResolutionDeclaredPublicOverObservedPriv IPResolution = "DECLARED_PUBLIC_OVER_OBSERVED_PRIVATE"
	IPResolutionVPNEGressResolved              IPResolution = "VPN_EGRESS_RESOLVED"
	IPResolutionAmbiguous                      IPResolution = "AMBIGUOUS"
	IPResolutionDeclaredOnly                   IPResolution = "DECLARED_ONLY"
)

// IPClass is the private/public/VPN classification used during IP calibration.
type IPClass string

const (
	IPClassPrivate IPClass = "PRIVATE"
	IPClassPublic  IPClass = "PUBLIC"
	IPClassVPN     IPClass = "VPN"
	IPClassUnknown IPClass = "UNKNOWN"
)

// LocalGrant is a client-local remembered authorization. It never changes the
// certificate TTL and never bypasses CA availability. The signature covers the
// canonical payload documented in schemas/local-grant.schema.json.
type LocalGrant struct {
	GrantID                    UUID      `json:"grant_id"`
	DeviceUUID                 UUID      `json:"device_uuid"`
	ProcessIdentity            string    `json:"process_identity"`
	TargetUUID                 UUID      `json:"target_uuid"`
	Principal                  string    `json:"principal"`
	PublicKeyFingerprintSHA256 string    `json:"public_key_fingerprint_sha256"`
	IssuedAt                   time.Time `json:"issued_at"`
	ExpiresAt                  time.Time `json:"expires_at"`
	Signature                  string    `json:"signature"`
	SignatureKeyID             string    `json:"signature_key_id,omitempty"`
}

// RiskAssessment is attached to pending approvals.
type RiskAssessment struct {
	Level RiskLevel  `json:"level"`
	Flags []RiskFlag `json:"flags"`
}

// -------------------------------------------------------------- audit ------

// AuditContext is supplied with a certificate request. All fields are untrusted
// caller input and MUST be reconciled server-side with the authenticated device
// and observed source IP.
type AuditContext struct {
	ConnectionMode ConnectionMode `json:"ConnectionMode"`

	SubjectUUID        UUID        `json:"Subject_UUID"`
	SubjectAccount     string      `json:"Subject_Account"`
	SubjectType        SubjectType `json:"Subject_Type"`
	SubjectOwnerUUID   *UUID       `json:"Subject_Owner_UUID,omitempty"`
	ApproverDeviceUUID *UUID       `json:"Approver_Device_UUID,omitempty"`

	InitiatorUUID     UUID     `json:"Initiator_UUID"`
	InitiatorHostname string   `json:"Initiator_Hostname"`
	InitiatorIP       string   `json:"Initiator_IP"`
	InitiatorPlatform Platform `json:"Initiator_Platform,omitempty"`
	InitiatorAccount  string   `json:"Initiator_Account,omitempty"`

	TargetUUID     UUID   `json:"Target_UUID"`
	TargetHostname string `json:"Target_Hostname"`
	TargetIP       string `json:"Target_IP"`

	AppContext       string           `json:"App_Context"`
	AppContextSource AppContextSource `json:"App_Context_Source"`

	// Required if and only if ConnectionMode == VIA_TRANSPORT_HOP.
	TransportHopUUID      *UUID  `json:"TransportHop_UUID,omitempty"`
	TransportHopHostname  string `json:"TransportHop_Hostname,omitempty"`
	TransportHopIP        string `json:"TransportHop_IP,omitempty"`
	TransportHopSessionID string `json:"TransportHop_Session_ID,omitempty"`
}

// AuditEvent is the immutable record written by ssh-cert-authority and shipped
// to WORM/SIEM storage. It is deliberately flat for columnar storage.
type AuditEvent struct {
	SchemaVersion string    `json:"SchemaVersion"`
	EventID       UUID      `json:"EventID"`
	RequestID     UUID      `json:"RequestID"`
	EventType     EventType `json:"EventType"`
	EventTime     time.Time `json:"EventTime"`
	RecordedAt    time.Time `json:"RecordedAt"`

	ConnectionMode ConnectionMode `json:"ConnectionMode"`

	SubjectUUID        UUID        `json:"Subject_UUID"`
	SubjectAccount     string      `json:"Subject_Account"`
	SubjectType        SubjectType `json:"Subject_Type"`
	SubjectOwnerUUID   *UUID       `json:"Subject_Owner_UUID,omitempty"`
	ApproverDeviceUUID *UUID       `json:"Approver_Device_UUID,omitempty"`

	InitiatorUUID     UUID     `json:"Initiator_UUID"`
	InitiatorHostname string   `json:"Initiator_Hostname"`
	InitiatorIP       string   `json:"Initiator_IP"`
	InitiatorPlatform Platform `json:"Initiator_Platform,omitempty"`
	InitiatorAccount  string   `json:"Initiator_Account,omitempty"`

	TargetUUID     UUID   `json:"Target_UUID"`
	TargetHostname string `json:"Target_Hostname"`
	TargetIP       string `json:"Target_IP"`

	AppContext       string           `json:"App_Context"`
	AppContextSource AppContextSource `json:"App_Context_Source"`

	TransportHopUUID      *UUID  `json:"TransportHop_UUID,omitempty"`
	TransportHopHostname  string `json:"TransportHop_Hostname,omitempty"`
	TransportHopIP        string `json:"TransportHop_IP,omitempty"`
	TransportHopSessionID string `json:"TransportHop_Session_ID,omitempty"`

	ObservedSourceIP       string             `json:"Observed_Source_IP,omitempty"`
	DeclaredInitiatorIP    string             `json:"Declared_Initiator_IP,omitempty"`
	DeclaredTransportHopIP string             `json:"Declared_TransportHop_IP,omitempty"`
	EffectivePublicIP      string             `json:"Effective_Public_IP,omitempty"`
	IPResolution           IPResolution       `json:"IP_Resolution,omitempty"`
	DeclaredIPClass        IPClass            `json:"Declared_IP_Class,omitempty"`
	ObservedIPClass        IPClass            `json:"Observed_IP_Class,omitempty"`
	Principals             []string           `json:"Principals"`
	TTLSeconds             int                `json:"TTL_Seconds"`
	CertificatePurpose     CertificatePurpose `json:"Certificate_Purpose,omitempty"`

	PublicKeyAlgorithm         PublicKeyAlgorithm `json:"PublicKey_Algorithm,omitempty"`
	PublicKeyFingerprintSHA256 string             `json:"PublicKey_Fingerprint_SHA256,omitempty"`

	CertificateSerial      string     `json:"Certificate_Serial,omitempty"`
	CertificateKeyID       string     `json:"Certificate_Key_ID,omitempty"`
	CAKeyID                string     `json:"CA_Key_ID,omitempty"`
	CertificateValidAfter  *time.Time `json:"Certificate_Valid_After,omitempty"`
	CertificateValidBefore *time.Time `json:"Certificate_Valid_Before,omitempty"`

	// BreakGlass offline activation fields. Required on
	// EventType=BREAK_GLASS_ACTIVATION and forbidden on every other EventType.
	// Certificate_Serial is forbidden on activation; use Cached_Certificate_Serial.
	BreakGlassEntitlementID EntitlementID    `json:"Break_Glass_Entitlement_ID,omitempty"`
	CachedCertificateSerial string           `json:"Cached_Certificate_Serial,omitempty"`
	ActivationResult        ActivationResult `json:"Activation_Result,omitempty"`
	ActivationMode          ActivationMode   `json:"Activation_Mode,omitempty"`
	ActivationReason        string           `json:"Activation_Reason,omitempty"`
	FailureReason           string           `json:"Failure_Reason,omitempty"`
	Reauthenticated         *bool            `json:"Reauthenticated,omitempty"`
	ExplicitConfirmed       *bool            `json:"Explicit_Confirmed,omitempty"`
	ReauthMethod            AuthMethod       `json:"Reauth_Method,omitempty"`

	ApproverUUID              *UUID      `json:"Approver_UUID,omitempty"`
	ApproverAccount           string     `json:"Approver_Account,omitempty"`
	ApprovalMethod            AuthMethod `json:"Approval_Method,omitempty"`
	ApprovedAt                *time.Time `json:"ApprovedAt,omitempty"`
	GrantID                   *UUID      `json:"Grant_ID,omitempty"`
	GrantType                 GrantType  `json:"Grant_Type,omitempty"`
	LocalGrantStatus          string     `json:"Local_Grant_Status,omitempty"`
	AutoSign                  *bool      `json:"Auto_Sign,omitempty"`
	ApprovalAssertionVerified *bool      `json:"Approval_Assertion_Verified,omitempty"`
	ApprovalAuthenticatedAt   *time.Time `json:"Approval_Authenticated_At,omitempty"`
	AttemptedAt               *time.Time `json:"AttemptedAt,omitempty"`
	DecisionReason            string     `json:"Decision_Reason,omitempty"`
	RoutingDenialReason       string     `json:"Routing_Denial_Reason,omitempty"`
	RememberedAuthorization   *bool      `json:"Remembered_Authorization,omitempty"`

	PolicyID       string         `json:"Policy_ID,omitempty"`
	PolicyDecision PolicyDecision `json:"Policy_Decision,omitempty"`
	PolicyReasons  []string       `json:"Policy_Reasons,omitempty"`

	RequestOrigin       RequestOrigin `json:"Request_Origin"`
	AttestationVerified *bool         `json:"Attestation_Verified,omitempty"`
	Attestation         *Attestation  `json:"Attestation,omitempty"`

	PrevRecordHash string `json:"Prev_Record_Hash,omitempty"`
	RecordHash     string `json:"Record_Hash,omitempty"`
}

// ------------------------------------------------------------ requests -----

// CertificateRequest is the POST /v1/certificates body. Only the public key is
// transmitted; the private key never leaves the caller.
type CertificateRequest struct {
	PublicKey                  string              `json:"public_key"`
	PublicKeyFingerprintSHA256 string              `json:"public_key_fingerprint_sha256,omitempty"`
	CertificatePurpose         CertificatePurpose  `json:"certificate_purpose,omitempty"`
	BreakGlassEntitlementID    EntitlementID       `json:"break_glass_entitlement_id,omitempty"`
	TTLSeconds                 int                 `json:"ttl_seconds"`
	Principals                 []string            `json:"principals"`
	Audit                      AuditContext        `json:"audit"`
	CertificateOptions         *CertificateOptions `json:"certificate_options,omitempty"`
	Attestation                *Attestation        `json:"attestation,omitempty"`
	LocalGrant                 *LocalGrant         `json:"local_grant,omitempty"`
	Client                     *ClientInfo         `json:"client,omitempty"`
}

// CertificateOptions are requested OpenSSH extensions/critical options. The CA
// may restrict them further.
type CertificateOptions struct {
	ForceCommand          string   `json:"force_command,omitempty"`
	SourceAddress         []string `json:"source_address,omitempty"`
	PermitPTY             *bool    `json:"permit_pty,omitempty"`
	PermitPortForwarding  *bool    `json:"permit_port_forwarding,omitempty"`
	PermitAgentForwarding *bool    `json:"permit_agent_forwarding,omitempty"`
	PermitX11Forwarding   *bool    `json:"permit_x11_forwarding,omitempty"`
}

// ClientInfo is optional telemetry, never an authorization input.
type ClientInfo struct {
	Component string `json:"component,omitempty"`
	Version   string `json:"version,omitempty"`
	OS        string `json:"os,omitempty"`
}

// RequestReceipt is the 202 response for a newly created request.
type RequestReceipt struct {
	RequestID        UUID      `json:"request_id"`
	Status           string    `json:"status"` // PENDING
	Revision         int       `json:"revision"`
	CreatedAt        time.Time `json:"created_at"`
	ExpiresAt        time.Time `json:"expires_at"`
	PollAfterSeconds int       `json:"poll_after_seconds"`
	PollURL          string    `json:"poll_url"`
}

// CertificateStatusResponse is the GET /v1/certificates/{request_id} response.
type CertificateStatusResponse struct {
	RequestID        UUID               `json:"request_id"`
	Status           RequestStatus      `json:"status"`
	Revision         int                `json:"revision"`
	CreatedAt        time.Time          `json:"created_at"`
	UpdatedAt        time.Time          `json:"updated_at"`
	ExpiresAt        time.Time          `json:"expires_at"`
	PollAfterSeconds int                `json:"poll_after_seconds,omitempty"`
	Decision         *DecisionSummary   `json:"decision,omitempty"`
	Certificate      *IssuedCertificate `json:"certificate,omitempty"`
	Failure          *IssuanceFailure   `json:"failure,omitempty"`
}

// DecisionSummary records the human decision.
type DecisionSummary struct {
	Decision        ApprovalDecision `json:"decision"`
	DecidedAt       time.Time        `json:"decided_at"`
	ApproverAccount string           `json:"approver_account,omitempty"`
	Reason          string           `json:"reason,omitempty"`
}

// IssuanceFailure describes a terminal signing failure.
type IssuanceFailure struct {
	Code      string `json:"code"`
	Message   string `json:"message"`
	Retryable bool   `json:"retryable"`
}

// IssuedCertificate is a short-lived OpenSSH user certificate.
type IssuedCertificate struct {
	Certificate             string                 `json:"certificate"`
	CAKeyID                 string                 `json:"ca_key_id"`
	Serial                  string                 `json:"serial"`
	KeyID                   string                 `json:"key_id"`
	Principals              []string               `json:"principals"`
	ValidAfter              time.Time              `json:"valid_after"`
	ValidBefore             time.Time              `json:"valid_before"`
	FingerprintSHA256       string                 `json:"fingerprint_sha256"`
	CertificateType         string                 `json:"certificate_type"` // "user"
	CertificatePurpose      CertificatePurpose     `json:"certificate_purpose,omitempty"`
	BreakGlassEntitlementID EntitlementID          `json:"break_glass_entitlement_id,omitempty"`
	IssuedAt                time.Time              `json:"issued_at"`
	Extensions              *CertificateExtensions `json:"extensions,omitempty"`
}

// CertificateExtensions is the effective extension set after policy enforcement.
type CertificateExtensions struct {
	PermitPTY             *bool    `json:"permit_pty,omitempty"`
	PermitPortForwarding  *bool    `json:"permit_port_forwarding,omitempty"`
	PermitAgentForwarding *bool    `json:"permit_agent_forwarding,omitempty"`
	PermitX11Forwarding   *bool    `json:"permit_x11_forwarding,omitempty"`
	ForceCommand          string   `json:"force_command,omitempty"`
	SourceAddress         []string `json:"source_address,omitempty"`
}

// ------------------------------------------------------------- approvals ---

// PendingApprovalList is the GET /v1/approvals/pending response.
type PendingApprovalList struct {
	Items            []PendingApproval `json:"items"`
	NextCursor       *string           `json:"next_cursor"`
	ServerTime       time.Time         `json:"server_time"`
	PollAfterSeconds int               `json:"poll_after_seconds"`
}

// PendingApproval is a read-only snapshot for the Windows approval UI.
type PendingApproval struct {
	RequestID               UUID                         `json:"request_id"`
	Revision                int                          `json:"revision"`
	Status                  string                       `json:"status"` // PENDING
	CreatedAt               time.Time                    `json:"created_at"`
	ExpiresAt               time.Time                    `json:"expires_at"`
	RequestedTTLSeconds     int                          `json:"requested_ttl_seconds"`
	CertificatePurpose      CertificatePurpose           `json:"certificate_purpose"`
	EffectiveTTLSeconds     int                          `json:"effective_ttl_seconds,omitempty"`
	ConnectionMode          ConnectionMode               `json:"connection_mode"`
	Subject                 SubjectRef                   `json:"subject"`
	ApproverDeviceUUID      *UUID                        `json:"approver_device_uuid"`
	ApprovalFallbackAt      *time.Time                   `json:"approval_fallback_at,omitempty"`
	Initiator               DeviceRef                    `json:"initiator"`
	Target                  DeviceRef                    `json:"target"`
	TransportHop            *DeviceRef                   `json:"transport_hop"`
	InitiatorAccount        string                       `json:"initiator_account,omitempty"`
	AppContext              string                       `json:"app_context"`
	AppContextSource        AppContextSource             `json:"app_context_source"`
	Principals              []string                     `json:"principals"`
	PublicKey               PublicKeySummary             `json:"public_key"`
	Risk                    RiskAssessment               `json:"risk"`
	AttestationVerified     bool                         `json:"attestation_verified"`
	PolicyID                string                       `json:"policy_id,omitempty"`
	PolicyReasons           []string                     `json:"policy_reasons,omitempty"`
	RememberedAuthorization *RememberedAuthorizationHint `json:"remembered_authorization,omitempty"`
}

// PublicKeySummary contains no key material expected by the UI beyond the
// fingerprint and algorithm.
type PublicKeySummary struct {
	Algorithm         PublicKeyAlgorithm `json:"algorithm"`
	FingerprintSHA256 string             `json:"fingerprint_sha256"`
	Comment           string             `json:"comment,omitempty"`
}

// RememberedAuthorizationHint is a bwssh-local hint only. It does not change
// certificate TTL or CA policy.
type RememberedAuthorizationHint struct {
	Matched bool   `json:"matched"`
	Scope   string `json:"scope,omitempty"` // APP_ONLY | APP_AND_TARGET | TARGET_ONLY
}

// ApprovalDecisionRequest is the POST /v1/approvals/{request_id}/decision body.
type ApprovalDecisionRequest struct {
	Decision                ApprovalDecision               `json:"decision"`
	ExpectedRevision        int                            `json:"expected_revision"`
	Reason                  string                         `json:"reason,omitempty"`
	Approver                ApproverIdentity               `json:"approver"`
	RememberedAuthorization *RememberedAuthorizationChoice `json:"remembered_authorization,omitempty"`
}

// ApproverIdentity is the human approver and authentication evidence.
type ApproverIdentity struct {
	Account         string     `json:"account"`
	DeviceUUID      UUID       `json:"device_uuid"`
	Hostname        string     `json:"hostname"`
	IP              string     `json:"ip"`
	AuthMethod      AuthMethod `json:"auth_method"`
	AuthenticatedAt time.Time  `json:"authenticated_at"`
	Assertion       string     `json:"assertion,omitempty"`
}

// RememberedAuthorizationChoice is audit-only; the CA MUST NOT use it to bypass
// approval or extend certificate validity.
type RememberedAuthorizationChoice struct {
	Enabled    bool   `json:"enabled"`
	Scope      string `json:"scope,omitempty"` // APP_ONLY | APP_AND_TARGET | TARGET_ONLY
	TTLSeconds int    `json:"ttl_seconds,omitempty"`
}

// ApprovalDecisionResponse is returned after a decision is recorded.
type ApprovalDecisionResponse struct {
	RequestID        UUID      `json:"request_id"`
	Status           string    `json:"status"` // APPROVED | DENIED | ISSUED
	Revision         int       `json:"revision"`
	DecidedAt        time.Time `json:"decided_at"`
	DecidedBy        string    `json:"decided_by,omitempty"`
	CertificateReady bool      `json:"certificate_ready"`
	PollAfterSeconds int       `json:"poll_after_seconds,omitempty"`
}

// ---------------------------------------------------------------- trust ----

// CAPublicKeyBundle is the GET /v1/ca/public-keys response.
type CAPublicKeyBundle struct {
	SchemaVersion       string          `json:"schema_version"`
	BundleVersion       int             `json:"bundle_version"`
	GeneratedAt         time.Time       `json:"generated_at"`
	RefreshAfterSeconds int             `json:"refresh_after_seconds"`
	Keys                []CAPublicKey   `json:"keys"`
	Revocation          *RevocationInfo `json:"revocation,omitempty"`
}

// CAPublicKey is one CA public key and its trust lifecycle state.
type CAPublicKey struct {
	KeyID             string      `json:"key_id"`
	Algorithm         string      `json:"algorithm"`
	PublicKey         string      `json:"public_key"`
	FingerprintSHA256 string      `json:"fingerprint_sha256"`
	Status            CAKeyStatus `json:"status"`
	NotBefore         time.Time   `json:"not_before"`
	NotAfter          *time.Time  `json:"not_after,omitempty"`
	GracePeriodEndsAt *time.Time  `json:"grace_period_ends_at,omitempty"`
	DeprecatedAt      *time.Time  `json:"deprecated_at,omitempty"`
	RevokedAt         *time.Time  `json:"revoked_at,omitempty"`
	RevocationReason  string      `json:"revocation_reason,omitempty"`
	ReplacedByKeyID   string      `json:"replaced_by_key_id,omitempty"`
}

// RevocationInfo points clients at the KRL.
type RevocationInfo struct {
	KRLAvailable           bool      `json:"krl_available"`
	KRLURL                 string    `json:"krl_url"`
	KRLVersion             int       `json:"krl_version"`
	KRLGeneratedAt         time.Time `json:"krl_generated_at"`
	KRLRefreshAfterSeconds int       `json:"krl_refresh_after_seconds"`
}

// ------------------------------------------------------------- devices -----

// DeviceEnrollmentRequest is the POST /v1/devices/enroll body. The CSR carries
// only the public half of the device mTLS key.
type DeviceEnrollmentRequest struct {
	DeviceUUID     UUID         `json:"device_uuid"`
	Hostname       string       `json:"hostname"`
	Platform       Platform     `json:"platform"`
	ClientType     ClientType   `json:"client_type"`
	SubjectUUID    UUID         `json:"subject_uuid"`
	SubjectAccount string       `json:"subject_account"`
	CSRPEM         string       `json:"csr_pem"`
	OSVersion      string       `json:"os_version,omitempty"`
	Attestation    *Attestation `json:"attestation,omitempty"`
}

// DeviceEnrollmentResponse is returned by POST /v1/devices/enroll. The CA, not
// the client, decides ApprovalCapable.
type DeviceEnrollmentResponse struct {
	DeviceUUID         UUID       `json:"device_uuid"`
	ClientType         ClientType `json:"client_type"`
	ApprovalCapable    bool       `json:"approval_capable"`
	MTLSCertificatePEM string     `json:"mtls_certificate_pem"`
	MTLSCAChainPEM     []string   `json:"mtls_ca_chain_pem"`
	DeviceToken        string     `json:"device_token"`
	TokenExpiresAt     time.Time  `json:"token_expires_at"`
	RegisteredAt       time.Time  `json:"registered_at"`
}

// DeviceRevocationRequest is the POST /v1/devices/{device_uuid}/revoke body.
type DeviceRevocationRequest struct {
	Reason                   string `json:"reason"`
	RevokeCertificates       *bool  `json:"revoke_certificates,omitempty"`
	RevokeApprovalCapability *bool  `json:"revoke_approval_capability,omitempty"`
	ClearBreakGlassCache     *bool  `json:"clear_break_glass_cache,omitempty"`
}

// DeviceRevocationResponse reports the accepted device revocation.
type DeviceRevocationResponse struct {
	DeviceUUID          UUID      `json:"device_uuid"`
	RevokedAt           time.Time `json:"revoked_at"`
	ApprovalCapable     bool      `json:"approval_capable"` // always false
	CertificatesRevoked int       `json:"certificates_revoked"`
	KRLVersionPending   bool      `json:"krl_version_pending"`
}

// DeviceStatus is the GET /v1/devices/{device_uuid} response. Device tokens
// may query only their own device; admin tokens may query any device.
type DeviceStatus struct {
	DeviceUUID                      UUID       `json:"device_uuid"`
	SubjectUUID                     UUID       `json:"subject_uuid"`
	SubjectAccount                  *string    `json:"subject_account,omitempty"`
	ClientType                      ClientType `json:"client_type"`
	Platform                        Platform   `json:"platform"`
	Hostname                        string     `json:"hostname"`
	ApprovalCapable                 bool       `json:"approval_capable"`
	ApprovalRevokedAt               *time.Time `json:"approval_revoked_at,omitempty"`
	LastSeenAt                      *time.Time `json:"last_seen_at,omitempty"`
	LastApprovalAt                  *time.Time `json:"last_approval_at,omitempty"`
	RevokedAt                       *time.Time `json:"revoked_at,omitempty"`
	RevocationReason                *string    `json:"revocation_reason,omitempty"`
	Revision                        int        `json:"revision"`
	CreatedAt                       time.Time  `json:"created_at"`
	UpdatedAt                       time.Time  `json:"updated_at"`
	ApprovalIdleRevokeAfterSeconds  int        `json:"approval_idle_revoke_after_seconds"`
	HeartbeatIdleRevokeAfterSeconds int        `json:"heartbeat_idle_revoke_after_seconds"`
}

// DeviceLifecycleEvent is an immutable device lifecycle event. It is a separate
// stream from certificate AuditEvent and is returned by
// GET /v1/devices/{device_uuid}/events.
type DeviceLifecycleEvent struct {
	SchemaVersion string                       `json:"SchemaVersion"`
	EventID       UUID                         `json:"EventID"`
	DeviceUUID    UUID                         `json:"DeviceUUID"`
	SubjectUUID   UUID                         `json:"SubjectUUID"`
	EventType     DeviceLifecycleEventType     `json:"EventType"`
	Actor         string                       `json:"Actor"`
	Reason        string                       `json:"Reason"`
	EventTime     time.Time                    `json:"EventTime"`
	RecordedAt    time.Time                    `json:"RecordedAt"`
	RequestID     *UUID                        `json:"RequestID,omitempty"`
	Details       *DeviceLifecycleEventDetails `json:"Details,omitempty"`
}

// DeviceLifecycleEventDetails is the strict optional Details object on a
// DeviceLifecycleEvent. All members are optional.
type DeviceLifecycleEventDetails struct {
	ClientType              ClientType `json:"client_type,omitempty"`
	Platform                Platform   `json:"platform,omitempty"`
	Hostname                string     `json:"hostname,omitempty"`
	ApprovalCapable         *bool      `json:"approval_capable,omitempty"`
	ApproverTokenTTLSeconds *int       `json:"approver_token_ttl_seconds,omitempty"`
	LastSeenAt              *time.Time `json:"last_seen_at,omitempty"`
	LastApprovalAt          *time.Time `json:"last_approval_at,omitempty"`
	ApprovalRevokedAt       *time.Time `json:"approval_revoked_at,omitempty"`
	RevocationReason        string     `json:"revocation_reason,omitempty"`
	RevokedBy               string     `json:"revoked_by,omitempty"`
}

// DeviceLifecycleEventList is the GET /v1/devices/{device_uuid}/events response.
type DeviceLifecycleEventList struct {
	Items      []DeviceLifecycleEvent `json:"items"`
	NextCursor *string                `json:"next_cursor"`
	ServerTime time.Time              `json:"server_time"`
}

// ---------------------------------------------------------------- audit -----

// AuditEventBatch is the POST /v1/audit/events body. Duplicate
// (batch_id, event_id) pairs are idempotent.
type AuditEventBatch struct {
	BatchID    UUID           `json:"batch_id"`
	DeviceUUID UUID           `json:"device_uuid"`
	SentAt     time.Time      `json:"sent_at"`
	Events     []AuditEvent   `json:"events"`
	Signature  BatchSignature `json:"signature"`
}

// BatchSignature signs the canonicalized batch payload.
type BatchSignature struct {
	Algorithm string    `json:"algorithm"` // ED25519 | ECDSA_P256
	KeyID     string    `json:"key_id"`
	Signature string    `json:"signature"`
	SignedAt  time.Time `json:"signed_at"`
	BatchHash string    `json:"batch_hash"`
}

// AuditBatchReceipt reports per-event acceptance, de-duplication and rejection.
type AuditBatchReceipt struct {
	BatchID    UUID                 `json:"batch_id"`
	Accepted   int                  `json:"accepted"`
	Duplicates int                  `json:"duplicates"`
	Rejected   []RejectedAuditEvent `json:"rejected"`
}

// RejectedAuditEvent identifies one event that could not be stored.
type RejectedAuditEvent struct {
	EventID UUID   `json:"event_id"`
	Code    string `json:"code"` // VALIDATION_FAILED | DUPLICATE | STORE_UNAVAILABLE
	Message string `json:"message"`
}

// ------------------------------------------------------ break-glass --------

// BreakGlassEntitlementCreateRequest is the POST /v1/break-glass/entitlements
// body. An approved, time-bounded emergency entitlement authorizes cache
// certificate issuance and 6h renewal without per-renewal human approval.
type BreakGlassEntitlementCreateRequest struct {
	SubjectUUID UUID      `json:"subject_uuid"`
	TargetUUIDs []UUID    `json:"target_uuids"`
	TTLSeconds  int       `json:"ttl_seconds"`
	NotBefore   time.Time `json:"not_before"`
	NotAfter    time.Time `json:"not_after"`
	ApprovedBy  string    `json:"approved_by"`
	Reason      string    `json:"reason"`
}

// BreakGlassEntitlement is returned by create/get/revoke APIs. RevokedAt and
// RevocationReason are required nullable fields; both are null until revoked.
type BreakGlassEntitlement struct {
	EntitlementID    EntitlementID               `json:"entitlement_id"`
	SubjectUUID      UUID                        `json:"subject_uuid"`
	TargetUUIDs      []UUID                      `json:"target_uuids"`
	TTLSeconds       int                         `json:"ttl_seconds"`
	NotBefore        time.Time                   `json:"not_before"`
	NotAfter         time.Time                   `json:"not_after"`
	ApprovedBy       string                      `json:"approved_by"`
	Reason           string                      `json:"reason"`
	Status           BreakGlassEntitlementStatus `json:"status"`
	CreatedAt        time.Time                   `json:"created_at"`
	RevokedAt        *time.Time                  `json:"revoked_at"`
	RevocationReason *string                     `json:"revocation_reason"`
}

// BreakGlassEntitlementRevokeRequest is the POST
// /v1/break-glass/entitlements/{entitlement_id}/revoke body.
type BreakGlassEntitlementRevokeRequest struct {
	Reason string `json:"reason"`
}

// BreakGlassEntitlementRevocationResponse reports the revoked entitlement and
// the number of unexpired cache certificates added to the KRL.
type BreakGlassEntitlementRevocationResponse struct {
	Entitlement              BreakGlassEntitlement `json:"entitlement"`
	RevokedCacheCertificates int                   `json:"revoked_cache_certificates"`
}

// --------------------------------------------------------------- errors ----

// Problem is an RFC 9457 application/problem+json response.
type Problem struct {
	Type              string         `json:"type"`
	Title             string         `json:"title"`
	Status            int            `json:"status"`
	Detail            string         `json:"detail,omitempty"`
	Instance          string         `json:"instance,omitempty"`
	Code              string         `json:"code"`
	RequestID         string         `json:"request_id"`
	RetryAfterSeconds *int           `json:"retry_after_seconds,omitempty"`
	Errors            []ProblemField `json:"errors,omitempty"`
}

// ProblemField is a field-level validation error.
type ProblemField struct {
	Field   string `json:"field"`
	Code    string `json:"code"`
	Message string `json:"message"`
}

// UUID is a canonical RFC 4122 UUID string. It is named for documentation
// clarity; device UUID values are metadata only.
type UUID string
