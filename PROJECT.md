# Smart Indian Meal Planning Agent

## Project Overview

Smart Indian Meal Planning Agent is an AI-powered food recommendation and meal planning platform that helps users decide what to cook based on available ingredients, personal preferences, regional cuisine choices, nutrition goals, and budget constraints.

The system combines RAG (Retrieval Augmented Generation), recommendation systems, knowledge graphs, and AI agents to generate realistic, culturally relevant, and personalized meal suggestions.

The goal is to solve a common everyday problem:

"What should I cook today with the ingredients I already have?"

---

# Core Objectives

The system should:

* Accept available ingredients from the user
* Understand user food preferences
* Retrieve relevant recipes
* Recommend dishes based on available ingredients
* Suggest regional cuisine options
* Generate step-by-step cooking instructions
* Analyze nutritional values
* Create weekly meal plans
* Generate grocery shopping lists
* Learn from user feedback over time

---

# Target Users

* Students
* Working professionals
* Families
* Home cooks
* Health-conscious individuals
* People with dietary restrictions

---

# User Profile System

Every user should have a personalized profile.

## User Preferences

Store:

* Vegetarian / Non-Vegetarian
* Vegan
* Spice Preference

  * Mild
  * Medium
  * Spicy
* Preferred Cuisines

  * Gujarati
  * Punjabi
  * Tamil
  * Kerala
  * Bengali
  * Rajasthani
  * Maharashtrian
  * Others
* Allergies
* Disliked Ingredients
* Favorite Ingredients
* Health Goals

## Health Goals

Examples:

* Weight Loss
* Weight Gain
* High Protein
* Low Carb
* Diabetic Friendly
* Heart Healthy
* Balanced Diet

---

# Main Feature 1: Ingredient-Based Dish Recommendation

Users provide available ingredients.

Example:

* Potato
* Onion
* Tomato
* Bhindi
* Rice
* Moong Dal

System should:

1. Search recipe database
2. Find matching recipes
3. Rank recipes by ingredient availability
4. Return best recommendations

Output:

* Dish Name
* Cuisine Type
* Missing Ingredients
* Cooking Time
* Difficulty Level
* Recipe Steps

---

# Main Feature 2: Regional Cuisine Intelligence

The system should understand Indian regional cuisines.

Supported Regions:

* Gujarati
* Punjabi
* Tamil Nadu
* Kerala
* Karnataka
* Andhra Pradesh
* Telangana
* Maharashtra
* Bengal
* Rajasthan
* Uttar Pradesh

Example:

User:

"I have curd, besan and rice."

Suggestions:

* Gujarati Kadhi Khichdi
* Punjabi Kadhi
* South Indian Mor Kuzhambu

---

# Main Feature 3: Nutrition Analysis

For every suggested dish provide:

* Calories
* Protein
* Carbohydrates
* Fat
* Fiber
* Estimated Serving Size

Nutrition data should be calculated using ingredient-level nutrition information.

---

# Main Feature 4: Healthy Meal Recommendations

Based on user goals.

Examples:

Weight Loss:

* Low calorie meals
* High fiber meals

High Protein:

* Paneer dishes
* Dal combinations
* Soy-based recipes

Diabetic Friendly:

* Low glycemic foods
* Controlled carbohydrate meals

---

# Main Feature 5: Weekly Meal Planner

Input:

* Family Size
* Budget
* Health Goal
* Preferred Cuisine

Output:

7-Day Meal Plan

For each day:

* Breakfast
* Lunch
* Dinner
* Snacks

System should avoid excessive repetition.

---

# Main Feature 6: Grocery List Generator

After meal planning:

Generate:

* Required Ingredients
* Quantities
* Missing Items

Example:

Need to Buy:

* Tomatoes
* Coriander
* Besan
* Curd

---

# Main Feature 7: Leftover Food Utilization

User enters leftovers.

Example:

* Leftover Rice
* Leftover Roti
* Curd

Suggestions:

* Curd Rice
* Masala Rice
* Roti Chivda
* Roti Pizza

Goal:

Reduce food wastage.

---

# Main Feature 8: Ingredient Compatibility Engine

The system should understand ingredient pairings.

Examples:

Good Pairings:

* Potato + Bhindi
* Potato + Cauliflower
* Brinjal + Tomato
* Paneer + Capsicum

Poor Pairings:

* Certain combinations that are uncommon in Indian cooking

The engine should prevent unrealistic recipe generation.

Future implementation may use Neo4j Knowledge Graph.

---

# Main Feature 9: User Feedback Learning

Users can:

* Like recipes
* Dislike recipes
* Save favorites

System should learn preferences.

Examples:

Likes:

* Paneer
* Gujarati Food

Dislikes:

* Brinjal
* Bitter Gourd

Future recommendations should improve automatically.

---

# Main Feature 10: Voice Assistant

User can speak:

"I have potatoes, onions and tomatoes. Suggest dinner."

Pipeline:

Speech → Text → Recipe Agent → Response

Technology:

* Faster Whisper

---

# AI Architecture

The project should use multiple AI components.

## RAG Layer

Purpose:

Retrieve recipes and food knowledge.

Sources:

* Recipe Dataset
* Cuisine Database
* Nutrition Database

Pipeline:

User Query
→ Embedding
→ Vector Search
→ Retrieved Recipes
→ LLM Response

---

## Recommendation Layer

Purpose:

Personalized ranking.

Factors:

* User preferences
* Health goals
* Ingredient availability
* Cuisine preferences

---

## Agent Layer

Agents:

### Inventory Agent

Analyzes available ingredients.

### Recipe Retrieval Agent

Retrieves matching recipes.

### Nutrition Agent

Calculates nutritional values.

### Meal Planner Agent

Creates weekly meal plans.

### Grocery Agent

Generates shopping lists.

### Preference Agent

Personalizes recommendations.

---

# Technology Stack

## Frontend

* Next.js
* React
* Tailwind CSS

## Backend

* FastAPI

## Database

* PostgreSQL

Stores:

* Users
* Preferences
* Meal Plans
* Feedback
* Saved Recipes

## Vector Database

* ChromaDB

Stores:

* Recipe Embeddings
* Cuisine Embeddings

## Future Knowledge Graph

* Neo4j

Stores:

* Ingredient Relationships
* Compatibility Graph

## AI Models

* Gemini API
* Llama Models
* Embedding Models

## Agent Framework

* LangGraph

---

# Dataset Requirements

Initial Goal:

5,000–10,000 Indian recipes

Recipe Structure:

* Recipe Name
* Ingredients
* Cuisine
* Meal Type
* Cooking Time
* Instructions
* Nutrition Data

Future Goal:

50,000+ recipes

---

# Future Enhancements

Phase 2:

* Seasonal Food Suggestions
* Festival Food Recommendations
* Smart Grocery Budgeting
* Family-Based Meal Planning
* AI Cooking Assistant

Phase 3:

* Image-Based Ingredient Detection
* Refrigerator Inventory Scanning
* Smart Kitchen Integration
* Multilingual Support
* Mobile Application

---

# Project Goal

Build a production-quality AI food intelligence platform that combines:

* RAG
* AI Agents
* Recommendation Systems
* Nutrition Intelligence
* Knowledge Graphs

to provide highly personalized Indian meal recommendations and planning.
