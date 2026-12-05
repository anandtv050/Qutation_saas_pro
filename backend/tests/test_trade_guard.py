"""Trade step guard: sample items are seeded only into an empty catalogue.

Needs the TEST database; runs only when QUOTELY_TEST_DB names it. Creates a temporary user and deletes it.
Run from backend/:
  QUOTELY_TEST_DB=db_quotation_saas_pro_test_04_12_2026 venv/Scripts/python.exe -m pytest tests/test_trade_guard.py
"""
import asyncio
import os

import asyncpg
import pytest
from dotenv import dotenv_values

import app.api.onboarding.service as svc
from app.api.onboarding import seed

TEST_DB = "db_quotation_saas_pro_test_04_12_2026"
EMAIL = "zz-trade-guard@example.com"
pytestmark = pytest.mark.skipif(os.getenv("QUOTELY_TEST_DB") != TEST_DB,
                                reason=f"set QUOTELY_TEST_DB={TEST_DB} to run against the test database")


async def _fnSetup():
    env = dotenv_values(os.path.join(os.path.dirname(__file__), "..", ".env"))
    pool = await asyncpg.create_pool(host=env["DB_HOST"], port=int(env["DB_PORT"]), user=env["DB_USER"],
                                     password=env["DB_PASSWORD"], database=TEST_DB, min_size=1, max_size=2)
    async with pool.acquire() as c:
        assert await c.fetchval("SELECT current_database()") == TEST_DB
        await c.execute("DELETE FROM tbl_inventory WHERE fk_bint_user_id = (SELECT pk_bint_user_id FROM tbl_user WHERE vchr_email = $1)", EMAIL)
        await c.execute("DELETE FROM tbl_user WHERE vchr_email = $1", EMAIL)
        uid = await c.fetchval(
            """INSERT INTO tbl_user (vchr_email, vchr_username, fk_bint_plan_id, vchr_plan_status,
                   dat_plan_start_date, dat_plan_end_date, bln_needs_onboarding)
               VALUES ($1, 'Trade Guard', (SELECT pk_bint_plan_id FROM tbl_subscription_plan WHERE vchr_plan_name = 'free_trial'),
                   'trial', CURRENT_DATE, CURRENT_DATE + 7, TRUE)
               RETURNING pk_bint_user_id""", EMAIL)
    return pool, uid


async def _fnTeardown(pool):
    async with pool.acquire() as c:
        await c.execute("DELETE FROM tbl_inventory WHERE fk_bint_user_id = (SELECT pk_bint_user_id FROM tbl_user WHERE vchr_email = $1)", EMAIL)
        await c.execute("DELETE FROM tbl_user WHERE vchr_email = $1", EMAIL)
    await pool.close()


async def _fnCount(pool, uid, strLike="%"):
    async with pool.acquire() as c:
        return await c.fetchval("SELECT COUNT(*) FROM tbl_inventory WHERE fk_bint_user_id = $1 AND vchr_item_code LIKE $2", uid, strLike)


def test_seeds_only_an_empty_catalogue_and_switching_trade_still_works():
    lstKeys = list(seed.fnLoadTrades().keys())
    strA, strB = lstKeys[0], lstKeys[1]

    async def run():
        pool, uid = await _fnSetup()
        try:
            s = svc.ClsOnboardingService(pool, uid)
            r1 = await s.fnSelectTrade(strA)
            assert r1["blnSeeded"] is True and await _fnCount(pool, uid) == len(seed.fnGetTrade(strA)["items"])
            r2 = await s.fnSelectTrade(strA)  # same trade again: nothing new
            assert r2["blnSeeded"] is False and await _fnCount(pool, uid) == len(seed.fnGetTrade(strA)["items"])
            r3 = await s.fnSelectTrade(strB)  # back and another trade: A's untouched samples swapped for B's
            assert r3["blnSeeded"] is True and await _fnCount(pool, uid) == len(seed.fnGetTrade(strB)["items"])
        finally:
            await _fnTeardown(pool)

    asyncio.run(run())


def test_no_seeding_when_the_user_already_has_items():
    async def run():
        pool, uid = await _fnSetup()
        try:
            async with pool.acquire() as c:
                await c.execute(
                    """INSERT INTO tbl_inventory (fk_bint_user_id, vchr_item_code, vchr_item_name, vchr_unit, dbl_unit_price)
                       VALUES ($1, 'OWN-1', 'My own camera', 'piece', 1999)""", uid)
                intService = await c.fetchval("SELECT fk_bint_service_id FROM tbl_user WHERE pk_bint_user_id = $1", uid)
            r = await svc.ClsOnboardingService(pool, uid).fnSelectTrade(list(seed.fnLoadTrades().keys())[0])
            assert r["blnSeeded"] is False
            assert await _fnCount(pool, uid, "SMP-%") == 0, "samples were seeded into a catalogue that had items"
            assert await _fnCount(pool, uid) == 1
            async with pool.acquire() as c:
                assert await c.fetchval("SELECT fk_bint_service_id FROM tbl_user WHERE pk_bint_user_id = $1", uid) == intService
        finally:
            await _fnTeardown(pool)

    asyncio.run(run())
