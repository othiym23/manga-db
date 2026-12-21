# Spec Delta: client/shopping-pwa

This change only adds requirements to `openspec/specs/client/shopping-pwa/`;
"Scan a barcode" is unchanged.

## ADDED Requirements

### Requirement: The barcode reader is unchanged

Reading a printed ISBN SHALL NOT change how the scan view reads barcodes. Until
the owner chooses to read a printed ISBN, the app SHALL NOT load or run any text
recognition, and the barcode reader SHALL read the same codes, at the same frame
interval, with the same filters and the same two-read rule, as before this
change. When the owner leaves text reading, the barcode reader SHALL resume.

#### Scenario: Scanning loads no text recognition

- **WHEN** the owner opens the scan view and a barcode with ISBN 9784065460795
  is read twice in a row
- **THEN** the app shows that ISBN's result, and no text recognition has been
  loaded or run

#### Scenario: Barcodes again after text reading

- **WHEN** the owner reads a printed ISBN, returns to the scan view, and a
  barcode with another ISBN is read twice in a row
- **THEN** the app shows the barcode's result

### Requirement: An ISBN is found in text

Where the app takes an ISBN as text (the typed field, and text read from print),
it SHALL find every ISBN-13 beginning `978` or `979`, and every ISBN-10, in the
text: with or without a leading `ISBN`, with hyphens or spaces, in half-width or
full-width characters, with an ISBN-10's check character `X`. It SHALL accept a
candidate only when its check digit is right, SHALL convert an ISBN-10 to its
ISBN-13, and SHALL ignore what follows an ISBN in a 日本図書コード (the Cコード
and the price). It SHALL report each valid ISBN once.

#### Scenario: A 日本図書コード

- **WHEN** the text is `ISBN978-4-949999-16-8 C3000 ¥2000E`
- **THEN** the app finds 9784949999168 and nothing else

#### Scenario: An older ISBN-10

- **WHEN** the text is `ISBN4-06-546079-4`
- **THEN** the app finds 9784065460795

#### Scenario: A wrong check digit

- **WHEN** the text is `ISBN978-4-949999-16-0`
- **THEN** the app finds no ISBN, and says so

#### Scenario: Pasted into the typed field

- **WHEN** the owner pastes `ISBN978-4-949999-16-8 C3000 ¥2000E` into the ISBN
  field and looks it up
- **THEN** the app shows the result for 9784949999168

### Requirement: Read a printed ISBN on request

The scan view SHALL offer a control, separate from the barcode reader,
「文字で読む」 (English "Read printed ISBN"), that reads text from the camera
and finds the ISBNs in it (requirement "An ISBN is found in text"). With one
ISBN found, the app SHALL show the result a scanned ISBN gets. With more than
one, the owner SHALL choose which to look up. With none, the app SHALL say so,
and SHALL offer another try and the typed field. Reading a printed ISBN SHALL
work with no network once the app has been prepared for offline use.

#### Scenario: A printed ISBN read

- **WHEN** the owner chooses 「文字で読む」 and the camera's text holds
  `ISBN978-4-949999-16-8 C3000 ¥2000E`
- **THEN** the app shows the result for 9784949999168, as a scan of that ISBN
  would

#### Scenario: Two ISBNs read

- **WHEN** the text read holds two valid ISBNs
- **THEN** the app lists both and looks up the one the owner chooses

#### Scenario: Nothing read

- **WHEN** the text read holds no valid ISBN
- **THEN** the app says no ISBN was found, and offers another try and the typed
  field

#### Scenario: Offline

- **WHEN** the app has been prepared for offline use, and the owner reads a
  printed ISBN with no network
- **THEN** the app finds the ISBN and shows its result from the cached data
