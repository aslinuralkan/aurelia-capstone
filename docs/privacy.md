# Privacy and security (WP8)

Owner: Celil Korkut. Reviewed with: Baran Salış (implementation), Aslınur Alkan (data).

A note can reveal what a person believes, worries about or is going through, so every note is
treated as sensitive. Text embeddings can be inverted back to text (Morris et al., EMNLP 2023),
so **note embeddings are personal data too**.

## 8.1 Data inventory

| Data | Table | Personal? | Purpose | Retention | Deleted when |
|---|---|---|---|---|---|
| Username | `users` | Yes | Sign-in | Until account deletion | `DELETE /api/me` |
| Password hash (scrypt, salted) | `users` | Yes | Sign-in | Until account deletion | `DELETE /api/me` |
| Shelf items and ratings | `shelf_items` | Yes | Recommendations | Until removed | Removal, account deletion |
| Reading position (chapter, paragraph, share read, last read) | `shelf_items` | Yes | Open a book where the reader left off | Until removed | Removal, account deletion |
| Note text, quoted sentence and its place | `notes` | Yes, sensitive | Reader's own use, recommendations | Until removed | Note delete, delete-all, account deletion |
| Note embedding | `note_embeddings` | Yes, sensitive | Recommendations, own-note search | Same as its note | Cascades with the note |
| Book data and embeddings | `books`, `book_embeddings` | No | Catalog | — | — |
| UCSD Goodreads data | local files only | Pseudonymous | Offline experiment | Project duration | Deleted after the project |
| Goodreads likes loaded into the app | `catalog_likes` | Pseudonymous (new integer ids, not the dataset's) | Collaborative filtering in the local demo | Project duration | Drop the table, or delete the books |

We collect no e-mail, real name, location, device ID or analytics. The web page loads no
third-party scripts, fonts or trackers (fonts are served by the app; checked by
`test_web_page_asks_nothing_from_other_servers`).

## 8.2 KVKK 6698 and GDPR checklist

| Principle | KVKK | GDPR | How Aurelia meets it | Evidence |
|---|---|---|---|---|
| Lawfulness, transparency | Art. 4, 10 | Art. 5(1)(a), 13 | Sign-in screen states that notes are private and deletable | `web/i18n.js` (`login.privacy`) |
| Purpose limitation | Art. 4(2)(c) | Art. 5(1)(b) | Notes are used only for the owner's recommendations and search | `recommender/service.py` |
| Data minimisation | Art. 4(2)(ç) | Art. 5(1)(c) | Username + password hash only; no e-mail or tracking | `users/models.py` |
| Storage limitation | Art. 7 | Art. 5(1)(e), 17 | Note, note embedding and account deletion | `notes/router.py`, `users/router.py` |
| Integrity, confidentiality | Art. 12 | Art. 5(1)(f), 32 | Owner-only queries, hashed passwords, no note text in logs | tests in `tests/test_api.py` |
| Right of access / portability | Art. 11 | Art. 15, 20 | `GET /api/me/export` (JSON) | `test_export` |
| Right to erasure | Art. 7, 11 | Art. 17 | `DELETE /api/notes/{id}`, `DELETE /api/notes`, `DELETE /api/me` | `test_deleting_a_note_deletes_its_embedding`, `test_delete_all_notes_and_account` |
| Privacy by design and default | — | Art. 25 | Notes private by default; no sharing endpoints exist | `notes/router.py` |

This is a student project, not legal advice. Before any public deployment, have the checklist
reviewed by the advisors.

## 8.3 Security objectives

| Objective | Design | Test |
|---|---|---|
| Confidentiality | Every note query filters on the signed-in user; other users' notes return 404; note search sends the query in the body; note text never logged; `Note.__repr__` hides text | `test_notes_are_private`, `test_note_text_never_reaches_logs` |
| Integrity | Only the owner can edit or delete; foreign keys and a rating CHECK constraint in the DB | `test_notes_are_private`, `test_shelf` |
| Authentication | Salted scrypt hashes, HMAC-signed expiring tokens, every request checked | `test_password_hash_and_token_roundtrip`, `test_auth_flow` |
| Availability | Cached index and HNSW index; Docker Compose restarts the API | Locust load test (O4) |
| Privacy | Minimal data, export, delete, embeddings handled as personal data | 8.2 above |
| Anonymity | Dataset ids are already anonymised; we never try to re-identify; usability results reported without names | Usability test protocol |

## 8.4 Deletion test

Automated in `tests/test_api.py`, run on SQLite and PostgreSQL in CI:

1. Create a note → one row in `notes` and one in `note_embeddings`.
2. Delete the note → both tables have zero rows.
3. Delete all notes of user A → user B's notes and embeddings stay.
4. Delete user B's account → B's shelf, notes and embeddings are gone; B's token stops working.

Manual check against the running stack:

```sql
SELECT count(*) FROM notes WHERE user_id = :id;
SELECT count(*) FROM note_embeddings ne JOIN notes n ON n.id = ne.note_id WHERE n.user_id = :id;
SELECT count(*) FROM note_embeddings WHERE note_id NOT IN (SELECT id FROM notes);  -- must be 0
```

## Known limits and follow-ups

* Database backups (if any are added) keep deleted data until they expire. Document the
  backup retention period before deploying anywhere.
* Tokens are stateless; deleting an account makes its token useless because the user no
  longer exists, but there is no server-side revocation list.
* The secret key in `docker-compose.yml` is a development default. Set `AURELIA_SECRET_KEY`.
* No rate limiting on sign-in yet.
