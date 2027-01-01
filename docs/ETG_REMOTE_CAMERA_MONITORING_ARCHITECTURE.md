# ETG Remote Camera Monitoring — Security and Integration Design

**Status:** Architecture and repository integration plan only. No camera hardware, vendor account, media gateway, stream, recording store or live monitoring has been connected.
**Access:** ETG owner only for the initial release.
**Coverage:** ETG office premises and explicitly designated staff working areas.
**Parent workspace:** ETG Business OS / Black Site.

## 1. Purpose and boundaries

Provide the owner with a secure way to check the safety and physical security of ETG premises remotely. The system may display live video from approved cameras, provide PTZ controls for supported cameras, show device health, and expose recordings only where recording is lawful and enabled.

This is a physical-security feature, not a covert employee-surveillance system. Cameras must be visibly installed, limited to documented security purposes, and accompanied by appropriate staff/visitor notices and any required consultation or consent. Do not place cameras in toilets, changing rooms, private rest areas or other places where people reasonably expect privacy. Do not record audio by default. Do not use facial recognition, emotion inference, productivity scoring or automated disciplinary decisions.

The initial release must not connect to personal devices, secretly activate cameras/microphones, bypass camera credentials, or access third-party camera systems without written authority.

## 2. Target architecture

```text
ETG Owner Dashboard (Black Site)
  └─ Existing ETG identity + MFA/passkey + recent re-authentication
      └─ Server-side owner authorization and camera permission check
          └─ Camera control API (allowlisted camera IDs/actions)
              └─ Private camera gateway / NVR / vendor-supported API
                  ├─ Live video relay (WebRTC preferred)
                  ├─ PTZ control adapter (only for supported devices)
                  ├─ Health/status polling
                  └─ Recording index (if enabled and lawful)

Camera gateway ── outbound authenticated connection ── ETG backend
ETG backend ── encrypted, short-lived session ── owner browser
All access and control actions ── append-only security audit events
```

The ETG web application must not expose raw RTSP/ONVIF endpoints or camera passwords to browsers. Cameras should remain on a private network. Use a dedicated gateway/NVR or a vendor-supported secure cloud API; never make camera administration ports or raw streams publicly reachable merely to make remote viewing work.

## 3. First-release capabilities

- Owner-only camera inventory grouped by site and zone.
- Camera status: online/offline, last check-in, gateway health and last error.
- Live viewing through a secure media relay with short-lived, scoped session tokens.
- PTZ controls only for cameras explicitly marked PTZ-capable and only while the owner has an active authorised viewing session.
- Optional motion/security event notifications from supported devices, with configurable quiet hours and deduplication.
- Recording index and playback only when retention, notice and legal review are complete.
- Access history: who viewed, which camera, when, session outcome, and PTZ commands. Avoid recording unnecessary viewing telemetry.

## 4. Security requirements

### Identity and authorization
- Reuse ETG identity; no separate camera password-based ETG login.
- Require verified MFA/passkey and recent re-authentication before live view, playback, PTZ, export or configuration.
- Initial access is the exact configured owner identity; staff, superusers and ordinary admins do not inherit access.
- Enforce authorization on every API request and media-session issuance. UI hiding is not authorization.
- Deny by default if MFA state, camera ownership, site permission or gateway trust cannot be verified.
- Use CSRF protection for browser control actions, rate limits and session revocation.

### Network and device security
- Keep cameras and NVR on a segmented private network; restrict outbound destinations and management access.
- Use unique, strong device credentials and rotate them after installer handover or suspected compromise.
- Store secrets only in a managed secret store or protected server environment; never commit them, log them, expose them in HTML or send them to the browser.
- Prefer TLS-protected vendor APIs and WebRTC media delivery. If a device only supports RTSP/ONVIF, terminate it inside the private gateway and relay a separately authenticated stream.
- Validate gateway certificates and device identities. No unauthenticated fallback.
- Disable unused services, default accounts, UPnP exposure and remote administration from the public internet.
- Keep firmware and gateway software updated; record versions and security advisories.

### Media and privacy
- No audio by default. No facial recognition or biometric identification in the initial system.
- Use camera zones and privacy masks to exclude neighbouring property, public spaces beyond what is necessary, and private areas.
- Recording disabled until a documented purpose, notice, retention schedule, access procedure and lawful basis have been approved.
- Apply short retention by default; automatically delete recordings at expiry unless a documented incident hold is approved.
- Restrict exports, watermark where supported, audit every playback/export and use expiring download links.
- Never use camera footage for hidden staff performance monitoring.

### Audit and incident response
- Append audit events for login/MFA result, live-view session issue/revoke, playback, PTZ command, export, camera configuration change and access denial.
- Record actor, camera ID, action, timestamp, outcome and reason; never record passwords, tokens or raw media in audit logs.
- Provide a revoke-all-sessions control and a procedure to disable a compromised camera/gateway.
- Treat gateway offline or stale telemetry as unknown status, not proof that the premises are safe.

## 5. Suggested data model (not yet implemented)

- `CameraSite`: site name, approved purpose, timezone, notice status, active flag.
- `CameraDevice`: site, human-readable label, zone, device type, PTZ capability, gateway reference, status, last_seen_at, enabled flag.
- `CameraPermission`: user, site/camera scope, permission, granted_by, expiry and revocation metadata. Initially only the owner.
- `CameraSession`: actor, camera, issued_at, expires_at, revoked_at, session state; store only a hash/reference to the media token.
- `CameraAuditEvent`: append-only actor/action/camera/timestamp/outcome metadata.
- `CameraRecordingReference`: opaque provider object reference, start/end, expiry, legal-hold state and access classification. Do not store media in the application database.

Before creating models or migrations, inspect the repository's current app registry and migration graph and reuse existing audit patterns. Do not create migrations against production without backup, rehearsal and explicit approval.

## 6. Integration points

- ETG dashboard tile: **Remote Cameras** inside the owner-only Black Site.
- Proposed route: `/business-os/black-site/cameras/`.
- Proposed API namespace: `/api/black-site/cameras/v1/`.
- Service boundary: `CameraProviderAdapter` with explicit methods for device status, issuing a view session, PTZ action and recording lookup. Provider-specific implementations must be allowlisted and tested.
- Configuration: feature disabled by default; explicit owner ID; gateway base URL; secret references; allowed camera IDs; recording and retention flags. Never place credential values in source control.
- Existing Black Site audit trail should receive camera access/control events after the existing event model is reviewed.

## 7. Provider-neutral onboarding checklist

Before implementation of a live adapter, obtain:
1. Camera/NVR make and exact model for each device.
2. Whether the device supports PTZ, ONVIF, RTSP, WebRTC or a documented vendor API.
3. Network layout and whether a private gateway/NVR already exists.
4. Whether live-only viewing is sufficient or recording/playback is required.
5. Site/zone list and camera placement/notice plan.
6. Confirmation that the owner controls the devices and the sites.

Do not request or paste passwords, QR setup secrets, recovery codes, stream URLs containing credentials or API keys into chat or GitHub. Configure secrets directly in the approved secret manager.

## 8. Delivery stages and acceptance

1. **Inventory and privacy review:** verify device models, ownership, camera zones, notices and recording purpose.
2. **Secure gateway:** private network, device hardening, secret storage, TLS and outbound-only integration.
3. **Read-only inventory:** owner-only list and health status; no live stream yet.
4. **Live view:** scoped expiring media sessions; test owner/non-owner, expired session, revoked session and gateway failure.
5. **PTZ:** allowlisted commands, rate limits, command audit and safe stop behaviour.
6. **Recording (optional):** only after lawful basis, notice, retention, deletion and evidence-hold workflows are approved.

Acceptance requires anonymous and non-owner denial, MFA enforcement, no public raw RTSP/ONVIF exposure, no credentials in browser/logs/repository, auditable PTZ and playback, expiry enforcement, privacy masks, and verified deletion/retention behaviour.

## 9. Current implementation status

This document is a design and integration milestone only. No camera hardware or vendor has been selected, and no camera endpoint, credential, live feed, recording, model, migration, dashboard control or production setting has been added. The feature must remain disabled until a supported device/gateway is selected and the security tests pass.
