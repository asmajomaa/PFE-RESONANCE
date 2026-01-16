"""
core/tuner.py

Part 3: ResonanceTuner - Exploration and Insight Generation Layer
Generates summaries, quizzes, exercises, roadmaps, and visualizations.
"""

import numpy as np
from typing import Dict, List, Tuple, Optional
import random
import re


class ResonanceTuner:
    """
    Generate actionable insights from resonance patterns.
    Transforms graph data into educational content.
    """
    
    def __init__(self, encoder, graph):
        """
        Initialize Resonance Tuner.
        
        Args:
            encoder: ResonanceEncoder instance
            graph: ResonanceGraph instance
        """
        self.encoder = encoder
        self.graph = graph
        
        print("ResonanceTuner initialized")
    
    def generate_summary(self, 
                        node_id: int,
                        num_sentences: int = 5) -> str:
        """
        Generate extractive summary for a material.
        
        Args:
            node_id: Node ID in graph
            num_sentences: Number of sentences for summary
            
        Returns:
            Summary string
        """
        node_data = self.graph.get_node(node_id)
        signature = node_data['signature']
        
        # Use encoder's summary generation
        summary = self.encoder.generate_summary(signature, num_sentences)
        
        return summary
    
    def generate_resonance_enhanced_summary(self,
                                           node_id: int,
                                           num_sentences: int = 5) -> Dict[str, any]:
        """
        Generate summary enhanced with resonance context.
        Highlights connections to other materials.
        
        Args:
            node_id: Node ID
            num_sentences: Base sentences for summary
            
        Returns:
            Dict with summary and resonance context
        """
        # Get basic summary
        summary = self.generate_summary(node_id, num_sentences)
        
        # Find resonant materials
        resonant_nodes = self.graph.get_resonant_nodes(node_id, top_k=3)
        
        # Build context
        context_lines = []
        for res_id, strength in resonant_nodes:
            res_node = self.graph.get_node(res_id)
            res_title = res_node['metadata'].get('title', f'Material {res_id}')
            res_type = res_node['metadata'].get('type', 'material')
            
            context_lines.append(
                f"• Connects to {res_type}: '{res_title}' (resonance: {strength:.2f})"
            )
        
        resonance_context = "\n".join(context_lines) if context_lines else "No strong connections"
        
        return {
            'summary': summary,
            'resonance_context': resonance_context,
            'connected_materials': len(resonant_nodes),
            'node_id': node_id
        }
    
    def generate_quiz(self,
                     node_id: int,
                     num_questions: int = 5,
                     difficulty: str = 'medium') -> List[Dict[str, any]]:
        """
        Generate quiz questions from material.
        
        Args:
            node_id: Node ID
            num_questions: Number of questions
            difficulty: 'easy', 'medium', 'hard'
            
        Returns:
            List of question dicts
        """
        node_data = self.graph.get_node(node_id)
        signature = node_data['signature']
        
        # Get sentences if available
        if 'sentences' not in signature:
            return []
        
        sentences = signature['sentences']
        
        # Extract key sentences (high centrality)
        if 'sentence_centrality' in signature:
            centrality = signature['sentence_centrality']
            # Get top sentences
            top_indices = np.argsort(centrality)[-num_questions*2:][::-1]
            key_sentences = [sentences[i] for i in top_indices]
        else:
            key_sentences = sentences[:num_questions*2]
        
        # Generate questions
        questions = []
        
        for i, sentence in enumerate(key_sentences[:num_questions]):
            question = self._create_question_from_sentence(
                sentence,
                question_num=i+1,
                difficulty=difficulty
            )
            if question:
                questions.append(question)
        
        return questions
    
    def generate_qcm(self,
                     node_id: int,
                     num_questions: int = 5,
                     difficulty: str = 'medium') -> List[Dict[str, any]]:
        """
        Generate Multiple Choice Questions (QCM) from material.
        
        Args:
            node_id: Node ID
            num_questions: Number of questions
            difficulty: 'easy', 'medium', 'hard'
            
        Returns:
            List of MCQ dicts
        """
        node_data = self.graph.get_node(node_id)
        signature = node_data['signature']
        
        if 'sentences' not in signature:
            return []
        
        sentences = signature['sentences']
        
        # Select key sentences
        if 'sentence_centrality' in signature:
            centrality = signature['sentence_centrality']
            top_indices = np.argsort(centrality)[-num_questions*2:][::-1]
            key_sentences = [sentences[i] for i in top_indices]
        else:
            key_sentences = sentences[:num_questions*2]
            
        questions = []
        for i, sentence in enumerate(key_sentences[:num_questions]):
            question = self._create_mcq_from_sentence(
                sentence, 
                sentences, # Use other sentences for distractors
                question_num=i+1,
                difficulty=difficulty
            )
            if question:
                questions.append(question)
                
        return questions

    def _create_mcq_from_sentence(self,
                                 sentence: str,
                                 all_sentences: List[str],
                                 question_num: int,
                                 difficulty: str) -> Optional[Dict]:
        """Create a multiple choice question from a sentence."""
        words = sentence.split()
        stopwords = {'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'is', 'are', 'was', 'were'}
        key_words = [w.strip('.,;:!?').lower() for w in words if len(w) > 5 and w.lower() not in stopwords]
        
        if not key_words:
            return None
            
        # Correct answer
        correct_answer = random.choice(key_words)
        
        # Generate distractors from other sentences
        distractors = set()
        for s in all_sentences:
            s_words = [w.strip('.,;:!?').lower() for w in s.split() if len(w) > 5 and w.lower() not in stopwords]
            for w in s_words:
                if w != correct_answer and w not in distractors:
                    distractors.add(w)
            if len(distractors) >= 10: break
            
        if len(distractors) < 3:
            # Fallback distractors if text is too short
            distractors.update(['option alpha', 'option beta', 'option gamma'])
            
        options = random.sample(list(distractors), 3) + [correct_answer]
        random.shuffle(options)
        
        question_text = sentence.replace(correct_answer, "______", 1)
        if question_text == sentence: # Replace failed (case sensitive maybe)
            # Try case insensitive replace
            pattern = re.compile(re.escape(correct_answer), re.IGNORECASE)
            question_text = pattern.sub("______", sentence, count=1)

        return {
            'question_num': question_num,
            'type': 'multiple_choice',
            'question': question_text,
            'options': options,
            'correct_answer': correct_answer,
            'difficulty': difficulty
        }

    def _create_question_from_sentence(self,
                                      sentence: str,
                                      question_num: int,
                                      difficulty: str) -> Optional[Dict]:
        """
        Create a question from a sentence.
        Uses fill-in-the-blank approach.
        
        Args:
            sentence: Source sentence
            question_num: Question number
            difficulty: Difficulty level
            
        Returns:
            Question dict or None
        """
        # Extract key terms (nouns, verbs)
        words = sentence.split()
        
        # Find important words (longer than 4 chars, not common words)
        stopwords = {'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with'}
        key_words = [w for w in words if len(w) > 4 and w.lower() not in stopwords]
        
        if not key_words:
            return None
        
        # Select word to blank based on difficulty
        if difficulty == 'easy':
            target_word = random.choice(key_words[-2:]) if len(key_words) >= 2 else key_words[0]
        elif difficulty == 'hard':
            target_word = random.choice(key_words[:2]) if len(key_words) >= 2 else key_words[0]
        else:  # medium
            target_word = random.choice(key_words)
        
        # Create blanked sentence
        question_text = sentence.replace(target_word, "______", 1)
        
        # Clean up punctuation
        target_clean = target_word.strip('.,;:!?')
        
        return {
            'question_num': question_num,
            'type': 'fill_in_blank',
            'question': question_text,
            'correct_answer': target_clean.lower(),
            'difficulty': difficulty,
            'original_sentence': sentence
        }
    
    def generate_exercises(self,
                          node_id: int,
                          num_exercises: int = 3) -> List[Dict[str, any]]:
        """
        Generate personalized exercises based on resonance patterns.
        
        Args:
            node_id: Source material node
            num_exercises: Number of exercises
            
        Returns:
            List of exercise dicts
        """
        # Find resonant TPs/exercises
        resonant_nodes = self.graph.get_resonant_nodes(node_id, top_k=10)
        
        # Filter for exercise-type materials
        exercises = []
        
        for res_id, strength in resonant_nodes:
            res_node = self.graph.get_node(res_id)
            res_type = res_node['metadata'].get('type', '')
            
            if res_type in ['tp', 'td', 'exercise']:
                exercises.append({
                    'node_id': res_id,
                    'title': res_node['metadata'].get('title', f'Exercise {res_id}'),
                    'type': res_type.upper(),
                    'resonance_strength': strength,
                    'recommendation_reason': f"Strongly resonates with studied material ({strength:.2f})"
                })
                
                if len(exercises) >= num_exercises:
                    break
        
        return exercises
    
    def generate_learning_roadmap(self,
                                 start_node_id: int,
                                 end_node_id: Optional[int] = None,
                                 max_steps: int = 5) -> Dict[str, any]:
        """
        Generate learning path between materials.
        
        Args:
            start_node_id: Starting material
            end_node_id: Target material (None = find best path)
            max_steps: Maximum steps in roadmap
            
        Returns:
            Roadmap dict with steps
        """
        if end_node_id is None:
            # Find best reachable node
            field = self.graph.get_field(start_node_id, hops=max_steps)
            field.discard(start_node_id)
            
            if not field:
                return {'steps': [], 'total_steps': 0}
            
            # Pick most central node in field
            field_centrality = {}
            for node in field:
                resonant = self.graph.get_resonant_nodes(node)
                field_centrality[node] = len(resonant)
            
            end_node_id = max(field_centrality.items(), key=lambda x: x[1])[0]
        
        # Find path
        path = self.graph.get_path(start_node_id, end_node_id)
        
        if not path:
            return {'steps': [], 'total_steps': 0, 'error': 'No path found'}
        
        # Build roadmap
        steps = []
        
        for i, node_id in enumerate(path):
            node_data = self.graph.get_node(node_id)
            
            step = {
                'step_num': i + 1,
                'node_id': node_id,
                'title': node_data['metadata'].get('title', f'Material {node_id}'),
                'type': node_data['metadata'].get('type', 'material')
            }
            
            # Add connection strength to next step
            if i < len(path) - 1:
                next_id = path[i + 1]
                if self.graph.graph.has_edge(node_id, next_id):
                    edge_data = self.graph.graph.edges[node_id, next_id]
                    step['connection_to_next'] = edge_data['strength']
            
            steps.append(step)
        
        return {
            'steps': steps,
            'total_steps': len(steps),
            'start_title': steps[0]['title'] if steps else '',
            'end_title': steps[-1]['title'] if steps else ''
        }
    
    def analyze_student_performance(self,
                                   quiz_results: List[Dict]) -> Dict[str, any]:
        """
        Analyze student quiz performance and identify weak areas.
        
        Args:
            quiz_results: List of quiz result dicts with node_id and score
            
        Returns:
            Analysis dict with recommendations
        """
        # Calculate statistics
        scores = [r['score'] for r in quiz_results]
        avg_score = np.mean(scores) if scores else 0
        
        # Identify weak materials (score < 0.6)
        weak_materials = [
            r for r in quiz_results if r['score'] < 0.6
        ]
        
        # Find related materials for weak areas
        recommendations = []
        
        for weak in weak_materials[:3]:  # Top 3 weak areas
            node_id = weak['node_id']
            node_data = self.graph.get_node(node_id)
            
            # Find resonant exercises
            exercises = self.generate_exercises(node_id, num_exercises=2)
            
            recommendations.append({
                'weak_material': node_data['metadata'].get('title', f'Material {node_id}'),
                'score': weak['score'],
                'recommended_exercises': exercises
            })
        
        return {
            'average_score': avg_score,
            'num_quizzes': len(quiz_results),
            'num_weak_areas': len(weak_materials),
            'weak_materials': weak_materials,
            'recommendations': recommendations
        }
    
    def generate_teacher_insights(self,
                                 all_quiz_results: List[Dict]) -> Dict[str, any]:
        """
        Generate insights for teacher dashboard.
        
        Args:
            all_quiz_results: List of all student quiz results
            
        Returns:
            Teacher insights dict
        """
        # Group by material
        material_performance = {}
        
        for result in all_quiz_results:
            node_id = result['node_id']
            score = result['score']
            
            if node_id not in material_performance:
                material_performance[node_id] = []
            
            material_performance[node_id].append(score)
        
        # Calculate per-material stats
        material_stats = []
        
        for node_id, scores in material_performance.items():
            node_data = self.graph.get_node(node_id)
            
            avg = np.mean(scores)
            pass_rate = sum(1 for s in scores if s >= 0.6) / len(scores)
            
            material_stats.append({
                'node_id': node_id,
                'title': node_data['metadata'].get('title', f'Material {node_id}'),
                'type': node_data['metadata'].get('type', 'material'),
                'avg_score': avg,
                'pass_rate': pass_rate,
                'num_students': len(scores)
            })
        
        # Sort by avg score (lowest first)
        material_stats.sort(key=lambda x: x['avg_score'])
        
        # Find problematic materials
        problematic = [m for m in material_stats if m['avg_score'] < 0.6]
        
        # Recommendations
        recommendations = []
        
        for prob in problematic[:3]:
            # Find central concepts (resonant materials)
            resonant = self.graph.get_resonant_nodes(prob['node_id'], top_k=3)
            
            related_topics = []
            for res_id, strength in resonant:
                res_node = self.graph.get_node(res_id)
                related_topics.append(
                    res_node['metadata'].get('title', f'Material {res_id}')
                )
            
            recommendations.append({
                'material': prob['title'],
                'issue': f"Low pass rate: {prob['pass_rate']:.1%}",
                'suggestion': f"Review in lecture: {prob['title']}",
                'related_topics': related_topics
            })
        
        return {
            'total_quizzes': len(all_quiz_results),
            'material_stats': material_stats,
            'problematic_materials': problematic,
            'recommendations': recommendations,
            'overall_pass_rate': np.mean([m['pass_rate'] for m in material_stats]) if material_stats else 0
        }
    
    def filter_by_frequency_band(self,
                                node_id: int,
                                target_frequency: float,
                                tolerance: float = 0.1) -> List[int]:
        """
        Find materials with similar frequency characteristics.
        Useful for finding structurally similar content.
        
        Args:
            node_id: Query node
            target_frequency: Target frequency value (0-1 normalized)
            tolerance: Matching tolerance
            
        Returns:
            List of matching node IDs
        """
        query_node = self.graph.get_node(node_id)
        query_profile = query_node['frequency_profile']
        
        # Find frequency band index
        band_idx = int(target_frequency * len(query_profile))
        query_value = query_profile[band_idx]
        
        matching = []
        
        for other_id in self.graph.graph.nodes:
            if other_id == node_id:
                continue
            
            other_node = self.graph.get_node(other_id)
            other_profile = other_node['frequency_profile']
            other_value = other_profile[band_idx]
            
            if abs(other_value - query_value) <= tolerance:
                matching.append(other_id)
        
        return matching


# Example usage
if __name__ == "__main__":
    print("ResonanceTuner requires encoder and graph instances")
    print("See demo/tuner_demo.py for complete example")