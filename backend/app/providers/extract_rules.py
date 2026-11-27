from app.engine.rules import extract_rules
from app.engine.turn import interpret_turn_rules


class RuleExtractor:
    name = "rules"
    live = False

    async def extract(self, transcript: str, pack, worker_id: str):
        return extract_rules(transcript, pack, worker_id=worker_id)

    async def interpret(self, visit, utterance: str, expecting: dict, pack):
        return interpret_turn_rules(visit, utterance, expecting, pack)
