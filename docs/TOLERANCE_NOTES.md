# BeaconCheck tolerance notes

## Current default

The engine and product default remains **1:5000** (denominator `5000`). This is the configurable default specified by PRD Section 6. It is not a claim of legal or regulatory compliance. Do not silently replace it with the candidate below.

## Unconfirmed candidate preset: Kogi State 1:3000

| Field | Value |
|---|---|
| Preset | `kogi_state_boundary_candidate` |
| Tolerance | 1:3000 closing error |
| Status | Unconfirmed candidate; not the default and not enabled automatically |
| Exact document name | *Survey Law* (Chapter S-17; KGSL No. 1 of 1991; Cap R10), including its subsidiary *Survey Regulations* |
| Jurisdiction | Kogi State, Nigeria |
| Provision | Part II, “Field Survey Methods,” Regulation 3, “Method of Survey of boundaries” |
| Source | [Survey Law PDF, Regulation 3 (PDF page 16)](https://ingranigeria.org/wp-content/uploads/filr/1209/SURVEY%20LAW.pdf#page=16) |

Regulation 3 describes parcel boundary methods as defining the boundary to an accuracy equivalent to a surround traverse with a closing error of 1:3,000. It also permits modifications authorized by the Surveyor-General for a particular survey. The source identifies itself as Kogi State legislation (KGSL No. 1 of 1991) and gives 27 August 1991 as its commencement date. This is a candidate tied to that jurisdiction and provision; applicability to a particular survey, current legal status, and any later amendments still require verification. It is not a nationwide Nigerian tolerance.

## Required report content

Every generated report must show the **active tolerance value** and its **source**, including the tolerance denominator and the source's status. For the current default, identify it as the PRD Section 6 configurable default (1:5000), not as a regulatory standard. If the candidate is explicitly selected in a future flow, identify it as the Kogi State candidate above and retain its unconfirmed status. For any other user-configured value, report the configured value and the supplied source; when no source was supplied, say “source not supplied.”

Do not imply statutory compliance from a numeric comparison. State only whether the computed traverse precision meets the configured tolerance. Keep the PRD's required limits statement in every report as well.
