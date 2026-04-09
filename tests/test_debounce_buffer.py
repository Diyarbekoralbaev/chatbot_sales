import asyncio


def test_debounce_combines_messages(monkeypatch):
    async def scenario():
        # Import module fresh-ish by patching debounce seconds env before import
        monkeypatch.setenv("AMO_BOT_DEBOUNCE_SECONDS", "0.05")

        import importlib
        from app.functions import webhook as wh

        importlib.reload(wh)

        calls = []

        async def fake_impl(raw_data, *, combined_text_override=None):
            calls.append((raw_data, combined_text_override))

        monkeypatch.setattr(wh, "_process_amo_message_impl", fake_impl)

        raw1 = {"message[add][0][id]": "1", "message[add][0][text]": "hello", "message[add][0][entity_id]": "10"}
        raw2 = {"message[add][0][id]": "2", "message[add][0][text]": "world", "message[add][0][entity_id]": "10"}

        parsed = {"origin": "x", "sender_id": "s", "chat_id": "c", "conversation_id": None, "lead_id": "10"}
        key = wh._debounce_key(parsed)

        await wh._queue_debounced_message(key=key, text="hello", raw_data=raw1)
        await wh._queue_debounced_message(key=key, text="world", raw_data=raw2)

        # Wait longer than debounce to allow flush
        await asyncio.sleep(0.12)

        assert len(calls) == 1
        used_raw, combined = calls[0]
        assert used_raw == raw2  # last raw data wins
        assert combined == "hello\nworld"

    asyncio.run(scenario())
