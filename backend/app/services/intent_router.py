import re
from dataclasses import dataclass, field
from app.schemas.conversation import IntentType

@dataclass
class IntentResult:
    intent: IntentType
    days: int | None = None
    meal_type: str | None = None
    ingredients: list[str] = field(default_factory=list)

class IntentRouter:
    """
    Lightweight regex/keyword-based intent router.
    Extracts basic parameters for the ConversationalService.
    """

    def __init__(self):
        self.meal_plan_keywords = ["meal plan", "schedule", "plan", "diet plan"]
        self.recommend_keywords = ["recommend", "suggest", "options", "ideas", "have", "got", "recipe"]
        
        # Regexes for entity extraction
        self.days_pattern = re.compile(r"(\d+)\s*day", re.IGNORECASE)
        self.meal_type_pattern = re.compile(r"\b(breakfast|lunch|dinner)\b", re.IGNORECASE)
        self.diet_pattern = re.compile(r"\b(vegetarian|vegan|high protein)\b", re.IGNORECASE)
        
    def route(self, message: str) -> IntentResult:
        msg_lower = message.lower()
        
        # 1. Detect Intent
        intent = IntentType.UNKNOWN
        
        # Check meal plan first as it's more specific
        if any(kw in msg_lower for kw in self.meal_plan_keywords):
            intent = IntentType.GENERATE_MEAL_PLAN
        elif any(kw in msg_lower for kw in self.recommend_keywords) or len(msg_lower.strip()) > 0:
            # Default to recommend if there's any text and no meal plan keyword
            intent = IntentType.RECOMMEND_RECIPES
            
        # 2. Extract Entities
        days = None
        if intent == IntentType.GENERATE_MEAL_PLAN:
            days_match = self.days_pattern.search(msg_lower)
            if days_match:
                try:
                    days = int(days_match.group(1))
                    days = max(1, min(7, days)) # Clamp to 1-7
                except ValueError:
                    days = 1
            else:
                days = 1 # Default
                
        meal_type = None
        meal_type_match = self.meal_type_pattern.search(msg_lower)
        if meal_type_match:
            meal_type = meal_type_match.group(1).lower()
        diets = self.diet_pattern.findall(msg_lower)
        ingredients = [d.lower() for d in diets]

        return IntentResult(
            intent=intent,
            days=days,
            meal_type=meal_type,
            ingredients=ingredients 
        )
