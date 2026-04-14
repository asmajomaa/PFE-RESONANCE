# Resonance Engine: Use Case & Feature Guide

The **Resonance Engine** is an advanced pedagogical orchestration platform that transforms static educational content into a dynamic, interconnected neural map. Below are the primary use cases available for both roles.

---

## 👨‍🏫 Teacher: Knowledge Architect

The teacher role is responsible for the **Ingestion & Mapping** of the curriculum.

### 1. Intelligence Ingestion (Upload)
- **Theory Injection**: Upload text-based lessons, papers, or markdown notes.
- **Categorization**: Tag content as *Theory*, *Exercise*, *Code*, or *Example* to influence how the engine connects them.
- **Multimodal Support**: The engine automatically handles character encoding and prepares text for neural analysis.

### 2. Knowledge Connectivity (The Graph)
- **Automatic Resonance**: As soon as a document is uploaded, the engine calculates its "Resonance" with every other node in the system.
- **Semantic Anchoring**: Closely related topics are physically anchored together in the 3D field, creating visual learning clusters.
- **Graph Pruning**: The engine uses a threshold-based manifold stabilization (mHC) to ensure only meaningful pedagogical connections are maintained.

---

## 🎓 Student: Knowledge Explorer

The student role focuses on **Deep Exploration & Retrieval**.

### 1. 3D Neural Navigation
- **Immersive Exploration**: Navigate through an interactive 3D field of knowledge nodes.
- **Visual Feedback**: Nodes are color-coded by type (e.g., Green for Theory, Blue for Exercises) and sized by their "Resonance Weight."
- **Focus Mode**: Click any node to "center" the field and focus on that specific concept.

### 2. Node Insights & Summarization
- **Frequency Profile**: View a visual breakdown of the "Resonance Frequencies" (pedagogical intensity) of a node.
- **Zero-Shot Summary**: Get a quick, AI-generated summary of complex materials without reading the full document.

### 3. On-Demand Evaluation (Tuner)
- **Personalized Quizzes**: Generate internal quizzes based on the content of a specific node.
- **QCM Generation**: Create multiple-choice questions to test comprehension quickly.
- **Interactive Exercises**: Dynamic generation of practical exercises related to the selected theory.

---

## 🛠️ Internal Mechanisms (The "Engine")

### Vector-Driven Persistence (Supabase + LanceDB)
Resonance Engine uses a dual-layer storage strategy:
1. **Metadata & Auth**: Handled by **Supabase** for secure, multi-tenant access.
2. **Vector Space**: Utilizes **LanceDB/pgvector** to store high-dimensional embeddings ($d=384$ or $1024$), allowing for instant semantic similarity checks.

### Resonance Encoder
The core ML pipeline translates text into **Pedagogical Signatures**. This isn't just a standard embedding; it includes a **Frequency Profile** that models the "rhythm" and "complexity" of the educational material.

---

## 🚀 Getting Started
1. **Log in** as a `teacher` to build the field.
2. **Upload** your curriculum materials.
3. **Switch** to a `student` account to explore the graph and generate test materials.
