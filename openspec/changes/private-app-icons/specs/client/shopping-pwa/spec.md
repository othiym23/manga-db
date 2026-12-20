# Spec Delta: client/shopping-pwa

Written against the requirement as archived by #321 (`pwa-theme-and-icons`);
this change merges after it.

## MODIFIED Requirements

### Requirement: Installed with the owner's icon

The manifest SHALL list a 192×192 and a 512×512 PNG icon and a 512×512 PNG icon
with purpose `maskable`, and the app SHALL link a 180×180 PNG
`apple-touch-icon`. The committed icons SHALL be placeholders, each generated
from one committed square placeholder source image, and SHALL be precached. When
the owner's square source image for the app is present on the Mac at deploy
time, the deployed icons SHALL be generated from it under the same file names,
in place of the placeholders; otherwise the deployed icons SHALL be the
committed placeholders. The owner's source image and the icons generated from it
SHALL NOT be committed. The deployed service worker's version SHALL be the
content hash of the deployed files, so it changes whenever the deployed icons
do. No source image SHALL be precached or served under `/shop/`.

#### Scenario: Manifest icons at their declared sizes

- **WHEN** the shop app's manifest is read
- **THEN** it lists icons of 192×192, 512×512 and 512×512 `maskable`, and each
  file exists and is a PNG of exactly its declared size

#### Scenario: Home Screen icon

- **WHEN** the app's head is read
- **THEN** it links an `apple-touch-icon` that is a 180×180 PNG

#### Scenario: Icons precached, source not

- **WHEN** the service worker's precache list is compared with the icon files
- **THEN** every icon the manifest or the head names is precached, and the
  placeholder source image is neither precached nor under `app/shop/`

#### Scenario: Deployed with the owner's icons

- **WHEN** the shop app is staged for deployment with an owner's source image
  present
- **THEN** each staged icon is the one generated from that source at its
  declared size, the staged precache list still names exactly the staged files
  plus `config.js`, the staged `VERSION` is the content hash of the staged files
  and differs from the committed `VERSION`, and no staged file is the owner's
  source image

#### Scenario: Deployed with the placeholders

- **WHEN** the shop app is staged for deployment with no owner's source image
- **THEN** every staged file is byte for byte the committed file of the same
  name, and no other file is staged

#### Scenario: The owner's icons are never tracked

- **WHEN** a path in the staging folder is checked against the repository's
  ignore rules, and the tracked files are listed
- **THEN** the path is ignored, and no tracked file is in the staging folder
