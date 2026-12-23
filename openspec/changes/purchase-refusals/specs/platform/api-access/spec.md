# Spec Delta: platform/api-access

## ADDED Requirements

### Requirement: A refusal reaches the client whole

A refusal the API returns SHALL carry its SQLSTATE as `code`, with its
`message`, `details` and `hint`, as a JSON body. This SHALL hold for every HTTP
status the refusal maps to, including 5xx, and for any script in the text,
Japanese included (#488).

#### Scenario: A 55000 refusal with a Japanese DETAIL keeps its code

- **WHEN** the owner's `record_purchase` names a copy that is already on a
  purchase line, and the function refuses with SQLSTATE `55000` and the DETAIL
  `個別資料_id=<id> has a purchase line`
- **THEN** the reply is JSON with `code` `55000` and that DETAIL, not a bare
  `Something went wrong`

#### Scenario: A 55000 refusal with a Japanese message keeps its code

- **WHEN** the owner's `create_publisher_for_variant` names a variant already
  linked to another 出版社, and the function refuses with SQLSTATE `55000` and
  the MESSAGE `variant <id> is linked to another 出版社`
- **THEN** the reply is JSON with `code` `55000` and that MESSAGE unchanged
