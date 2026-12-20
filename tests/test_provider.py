"""Provider contract tests. All HTTP requests are handled by MockTransport."""

import copy
import json
from pathlib import Path
import unittest

import httpx

from app.ai import Adapter, InvalidEvidence, ProviderError, UnsupportedDraft
from app.schemas import ApprovedRole
from app.posting import compose

ROOT = Path(__file__).resolve().parents[1]
ROLE = json.loads((ROOT / "demo-data/approved.json").read_text(encoding="utf-8"))
JD = (ROOT / "demo-data/jd.txt").read_text(encoding="utf-8").strip()


def draft_payload() -> dict:
    role = copy.deepcopy(ROLE)
    for criterion in role["criteria"]:
        del criterion["id"]
    return role


def generated(payload: dict) -> dict:
    return {
        "candidates": [
            {
                "finishReason": "STOP",
                "content": {"parts": [{"text": json.dumps(payload)}]},
            }
        ]
    }


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    async def test_gemini_isolation_and_budget(self):
        calls = []
        claims = []

        def respond(request):
            self.assertEqual(request.headers["x-goog-api-key"], "dummy-test-key")
            self.assertNotIn("dummy-test-key", str(request.url))
            body = json.loads(request.content)
            calls.append((request.url.path, body))
            if request.url.path.endswith(":generateContent"):
                return httpx.Response(200, json=generated(draft_payload()))
            if request.url.path.endswith(":batchEmbedContents"):
                return httpx.Response(
                    200, json={"embeddings": [{"values": [2, 0]}, {"values": [0, 2]}]}
                )
            self.fail("Unexpected HTTP path")

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            adapter = Adapter(
                "live", provider="gemini", api_key="dummy-test-key",
                model="gemini-test", embedding_model="embedding-test",
                client=client, claim_call=lambda: claims.append(1),
                sample_role=ROLE, sample_jd=JD,
            )
            draft = await adapter.draft(JD)
            vectors = await adapter.embed(["Python APIs"], ["Built our service with Python."])

        self.assertEqual(draft.model_dump(), ROLE)
        self.assertEqual(vectors, [[1.0, 0.0], [0.0, 1.0]])
        self.assertEqual(len(claims), 2)
        self.assertEqual(len(calls), 2)
        generation, embeddings = calls[0][1], calls[1][1]
        self.assertEqual(json.loads(generation["contents"][0]["parts"][0]["text"]), {"jd": JD})
        self.assertNotIn("Built our service", json.dumps(generation))
        self.assertNotIn("tools", generation)
        self.assertEqual(
            [item["content"]["parts"][0]["text"] for item in embeddings["requests"]],
            ["Python APIs", "Built our service with Python."],
        )

    async def test_provider_retry_consumes_budget(self):
        claims = []
        attempts = 0

        def respond(request):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                return httpx.Response(503, json={"error": {"message": "unavailable"}})
            return httpx.Response(
                200, json={"embeddings": [{"values": [1.0]}, {"values": [2.0]}]}
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            adapter = Adapter(
                "live", provider="gemini", api_key="dummy-test-key",
                client=client, claim_call=lambda: claims.append(1),
            )
            self.assertEqual(await adapter.embed(["Python"], ["Python APIs"]), [[1.0], [1.0]])
        self.assertEqual(attempts, 2)
        self.assertEqual(len(claims), 2)

    async def test_denied_budget_sends_nothing(self):
        def respond(request):
            self.fail("Provider was called without a budget claim")

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            adapter = Adapter(
                "live", provider="gemini", api_key="dummy-test-key",
                client=client, claim_call=lambda: False,
            )
            with self.assertRaises(ProviderError) as raised:
                await adapter.embed(["Python"], ["Python APIs"])
            self.assertEqual(raised.exception.status, 429)

    async def test_bad_vectors_fail_closed(self):
        for vectors in (
            [{"values": [1, 2]}],
            [{"values": [1, 0]}, {"values": [0]}],
            [{"values": [1, 0]}, {"values": [0, 0]}],
            [{"values": [1, 0]}, {"values": ["0", 1]}],
        ):
            with self.subTest(vectors=vectors):
                def respond(request):
                    return httpx.Response(200, json={"embeddings": vectors})

                async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
                    adapter = Adapter(
                        "live", provider="gemini", api_key="dummy-test-key", client=client,
                    )
                    with self.assertRaises(InvalidEvidence):
                        await adapter.embed(["Python"], ["Python APIs"])

    async def test_unsupported_generated_facts_are_removed(self):
        payload = draft_payload()
        payload.update(apply="https://unsupplied.example.com", compensation="$9000")

        def respond(request):
            return httpx.Response(200, json=generated(payload))

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            adapter = Adapter("live", provider="gemini", api_key="dummy-test-key", client=client)
            role = await adapter.draft(JD)
        self.assertIsNone(role.apply)
        self.assertIsNone(role.compensation)
        posting = compose(ApprovedRole.model_validate(role.model_dump()))
        self.assertFalse(posting["ready"])
        self.assertEqual(posting["missing"], ["apply"])
        self.assertNotIn("unsupplied.example.com", posting["text"])

    async def test_unsafe_generated_criteria_are_rejected(self):
        payload = draft_payload()
        payload["criteria"][0]["terms"] = [["gender"]]

        def respond(request):
            return httpx.Response(200, json=generated(payload))

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            adapter = Adapter("live", provider="gemini", api_key="dummy-test-key", client=client)
            with self.assertRaises(UnsupportedDraft):
                await adapter.draft(JD)

    async def test_fixture_does_not_fabricate_unknown_draft(self):
        adapter = Adapter("fixture", provider="gemini", sample_role=ROLE, sample_jd=JD)
        self.assertEqual((await adapter.draft(JD)).model_dump(), ROLE)
        with self.assertRaises(UnsupportedDraft):
            await adapter.draft("An unrelated job description for a support manager.")
        first = await adapter.embed(["Python"], ["Used Python to build services."])
        second = await adapter.embed(["Python"], ["Used Python to build services."])
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
