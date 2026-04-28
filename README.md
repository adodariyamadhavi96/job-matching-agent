# 🚀 CareerPilot — AI-Powered Job Matching Agent

![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18.0-61DAFB?logo=react&logoColor=black)
![TailwindCSS](https://img.shields.io/badge/Tailwind_CSS-38B2AC?logo=tailwind-css&logoColor=white)
![Gemini](https://img.shields.io/badge/Google_Gemini-AI-orange?logo=google)

CareerPilot/MatchAgent is an intelligent, full-stack application that acts as your personal AI recruiter. It takes your candidate profile, searches the live web for active job listings, and uses Large Language Models (LLMs) to score, rank, and explain your best market matches.

## ✨ Key Features

*  **Live Market Search:** Integrates with the Tavily Search API to scrape real-time, active job listings across the web.
*  **AI Scoring Engine:** Uses Google Gemini 2.5 Flash to deeply analyze your resume against job descriptions, outputting a precise Match Score (0-100%) and personalized gap analysis.
*  **Modern Glassmorphism UI:** A beautiful, responsive React frontend styled with Tailwind CSS, featuring dark mode and professional dashboards.
*  **Kanban Tracker:** A built-in, drag-and-drop application tracking system (ATS) to manage your job pipeline (Saved, Applied, Interviewing, Offer).
* ⚡ **High-Performance Backend:** Built with FastAPI for asynchronous, lightning-fast API responses and SSE (Server-Sent Events) for real-time loading states.

## 💻 Tech Stack

**Backend:** Python, FastAPI, SQLite, Pydantic, APScheduler  
**Frontend:** React (Standalone), Tailwind CSS, HTML5  
**AI & Data:** Google Gemini API, Tavily Search API  
**Testing:** Pytest, HTTPX  

---

## 📸 Screenshots

| Profile Setup | AI Results Dashboard | Application Tracker |
| :---: | :---: | :---: |
| ![Profile Setup](assets/profile.PNG) | ![AI Dashboard](assets/dashboard.PNG) | ![Kanban Tracker](assets/tracker.PNG) |
---

## ⚙️ Installation & Setup

### 1. Clone the repository
```bash
git clone [https://github.com/yourusername/job-matching-agent.git](https://github.com/yourusername/job-matching-agent.git)
cd job-matching-agent
