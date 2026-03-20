# Zodl ZIP-324 Payment Links

This repository contains a reference implementation of ZIP-324-style payment links for Zodl onboarding.

## What is implemented

- strict ZIP-324 URI parsing and rendering for testnet and mainnet
- reference Bech32 validation and deterministic note-commitment derivation
- outbound and inbound payment lifecycle state machines
- an in-memory HTTP service for payment creation, status, cancellation, note resolution, install pages, and app-link metadata
- iOS and Android reference client adapters exposing:
  - `handle_incoming_payment_link`
  - `verify_inbound_claim`
  - `finalize_inbound_claim`
  - `cancel_outbound_payment`
- end-to-end tests covering sender creation, recipient claim, finalization, and cancellation

## Running tests

```bash
python3 -m unittest discover -s . -p 'test_*.py'
```

## Important note

This is a pure-Python reference stack intended to validate the product flow, service contract, and test vectors in an empty workspace. Production Zodl integration still needs native wallet SDK plumbing for real Sapling key derivation, transaction funding, and sweep execution.
