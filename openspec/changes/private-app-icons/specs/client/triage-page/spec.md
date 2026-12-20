# Spec Delta: client/triage-page

Written against the requirement as archived by #321 (`pwa-theme-and-icons`);
this change merges after it.

## MODIFIED Requirements

### Requirement: The page is installable with the owner's icon

The page SHALL link a web app manifest that names it 「新刊候補」, starts and is
scoped at `/triage/`, and displays standalone. The manifest SHALL list a 192×192
and a 512×512 PNG icon and a 512×512 PNG icon with purpose `maskable`, and the
page SHALL link a 180×180 PNG `apple-touch-icon`. The committed icons SHALL be
placeholders, each generated from one committed square placeholder source image.
When the owner's square source image for the page is present on the Mac at
deploy time, the deployed icons SHALL be generated from it under the same file
names, in place of the placeholders; otherwise the deployed icons SHALL be the
committed placeholders. The owner's source image and the icons generated from it
SHALL NOT be committed. No source image SHALL be served under `/triage/`.

#### Scenario: Manifest icons at their declared sizes

- **WHEN** the triage page's manifest is read
- **THEN** it lists icons of 192×192, 512×512 and 512×512 `maskable`, and each
  file exists and is a PNG of exactly its declared size

#### Scenario: Home Screen icon

- **WHEN** the page's head is read
- **THEN** it links the manifest and an `apple-touch-icon` that is a 180×180 PNG

#### Scenario: Source image not shipped

- **WHEN** the files under `app/triage/` are listed
- **THEN** none is the placeholder source image

#### Scenario: Deployed with the owner's icons

- **WHEN** the triage page is staged for deployment with an owner's source image
  present
- **THEN** each staged icon is the one generated from that source at its
  declared size, every other staged file is byte for byte the committed file,
  and no staged file is the owner's source image

#### Scenario: Deployed with the placeholders

- **WHEN** the triage page is staged for deployment with no owner's source image
- **THEN** every staged file is byte for byte the committed file of the same
  name, and no other file is staged
