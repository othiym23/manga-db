# Spec Delta: client/triage-page

## ADDED Requirements

### Requirement: Candidates show Amazon's cover

For each candidate whose ISBN begins `978`, the page SHALL load Amazon's cover
image addressed by the ISBN's ISBN-10, sending no Referer, and SHALL show it on
the candidate's card, marked as Amazon's. An image whose natural width and
height are both at or below the placeholder's size SHALL count as no image, and
the card SHALL then show no image or placeholder. The page SHALL make no Amazon
request for a candidate whose ISBN begins `979` or that has no ISBN, and SHALL
NOT request any other Amazon resource.

#### Scenario: Candidate with an Amazon image

- **WHEN** a candidate's ISBN is 9784065460795, and Amazon's address for ISBN-10
  4065460794 answers with a cover image
- **THEN** the candidate's card shows that image, marked as Amazon's

#### Scenario: Candidate with the placeholder

- **WHEN** Amazon's address for a candidate's ISBN-10 answers with a 1×1 image
- **THEN** the candidate's card shows no image or placeholder

#### Scenario: Candidate with a 979 ISBN

- **WHEN** a candidate's ISBN begins `979`
- **THEN** the page makes no request to Amazon for it
