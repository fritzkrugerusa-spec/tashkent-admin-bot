# Target architecture

The current implementation uses a strangler path: legacy aiogram/Mini App handlers remain intact while `app/core`, `app/api/v1.py` and additive database tables provide a controlled migration seam. Future wallet, session, audit and outbox services must be introduced behind adapters and switched only after characterization, reconciliation and rollback tests.
