# Wavelog QRZ.RU Sync

Experimental bridge between Wavelog and QRZ.RU Logbook (not QRZ.com).

Status: development; no live synchronization yet. Wavelog remains the authoritative source. QRZ.RU API endpoints, authentication and response semantics must be verified before enabling network writes.

## MVP
- Read QSO records from Wavelog.
- Prepare ADIF batches of at most 100 records and 4 MB.
- Track successful submissions locally; never delete remote QSOs.
- Keep credentials outside Git; use a read-only Wavelog token.
- Confirmation retrieval is a subsequent milestone; never map QRZ.RU confirmations to QRZ.com or LoTW flags.

References: [Wavelog API](https://docs.wavelog.org/developer/api/) and [QRZ.RU](https://www.qrz.ru/).
