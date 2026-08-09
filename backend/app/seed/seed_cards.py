"""Loads app/seed/data/cards.json, chunks each card, embeds the chunks, and
upserts everything into Postgres. Also seeds the single admin user from
settings so the dashboard is usable immediately.

Usage:
    python -m app.seed.seed_cards
"""
import asyncio
import json
from pathlib import Path

from sqlalchemy import delete, select

from app.core.config import settings
from app.core.security import hash_password
from app.db.models import AdminUser, CardChunk, CreditCard
from app.db.session import AsyncSessionLocal
from app.rag.chunking import build_card_chunks
from app.rag.embeddings import embed_texts

CARDS_PATH = Path(__file__).parent / "data" / "cards.json"


async def seed_cards() -> None:
    cards = json.loads(CARDS_PATH.read_text())

    async with AsyncSessionLocal() as db:
        # Idempotent: wipe existing card data so re-running the seed script is safe.
        await db.execute(delete(CardChunk))
        await db.execute(delete(CreditCard))
        await db.commit()

        for card in cards:
            db_card = CreditCard(
                name=card["name"],
                issuer=card["issuer"],
                network=card.get("network"),
                annual_fee=card.get("annual_fee", 0),
                apr_min=card.get("apr_min"),
                apr_max=card.get("apr_max"),
                reward_type=card.get("reward_type"),
                reward_summary=card.get("reward_summary"),
                signup_bonus=card.get("signup_bonus"),
                credit_score_requirement=card.get("credit_score_requirement"),
                foreign_transaction_fee=card.get("foreign_transaction_fee"),
                best_for=card.get("best_for", []),
                raw_json=card,
            )
            db.add(db_card)
            await db.flush()  # get db_card.id

            drafts = build_card_chunks(card)
            embeddings = await embed_texts([d.chunk_text for d in drafts])

            for draft, embedding in zip(drafts, embeddings):
                db.add(
                    CardChunk(
                        card_id=db_card.id,
                        chunk_type=draft.chunk_type,
                        chunk_text=draft.chunk_text,
                        embedding=embedding,
                    )
                )

            print(f"Seeded {db_card.name} ({len(drafts)} chunks)")

        await db.commit()
    print(f"Done: seeded {len(cards)} cards.")


async def seed_admin_user() -> None:
    async with AsyncSessionLocal() as db:
        existing = await db.execute(
            select(AdminUser).where(AdminUser.email == settings.admin_seed_email)
        )
        if existing.scalar_one_or_none():
            print(f"Admin user {settings.admin_seed_email} already exists, skipping.")
            return

        db.add(
            AdminUser(
                email=settings.admin_seed_email,
                password_hash=hash_password(settings.admin_seed_password),
            )
        )
        await db.commit()
        print(f"Seeded admin user {settings.admin_seed_email}.")


async def main() -> None:
    await seed_admin_user()
    await seed_cards()


if __name__ == "__main__":
    asyncio.run(main())
