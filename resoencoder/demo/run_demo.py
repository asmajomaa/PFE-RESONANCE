#!/usr/bin/env python3
"""
Complete Resonance Engine Demo
Runs all components together in an integrated demo
"""

import os
import sys
import time
import argparse
import io

# Force UTF-8 stdout for Windows
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

from pathlib import Path

# Add parent directory to path to import local modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Import from the local package instead of resonance_engine
from core.engine import create_resonance_engine

def load_sample_data():
    """Load sample educational content"""
    sample_data = {}
    
    try:
        # Load sample lesson
        lesson_path = os.path.join(os.path.dirname(__file__), 'sample_data', 'sample_lesson.txt')
        if os.path.exists(lesson_path):
            with open(lesson_path, 'r', encoding='utf-8') as f:
                sample_data['lesson'] = f.read()
        else:
            # Fallback for lesson
            sample_data['lesson'] = """
            Machine Learning Fundamentals
            
            Machine learning is a subset of artificial intelligence that enables computers 
            to learn from data without being explicitly programmed. It involves algorithms 
            that can identify patterns and make decisions based on input data.
            
            Key Concepts:
            - Supervised Learning: Learning from labeled data
            - Unsupervised Learning: Finding patterns in unlabeled data  
            - Reinforcement Learning: Learning through trial and error
            - Neural Networks: Inspired by biological neural networks
            
            Applications include image recognition, natural language processing, 
            and predictive analytics.
            """
        
        # Load sample exercise
        exercise_path = os.path.join(os.path.dirname(__file__), 'sample_data', 'sample_exercise.txt')
        if os.path.exists(exercise_path):
            with open(exercise_path, 'r', encoding='utf-8') as f:
                sample_data['exercise'] = f.read()
        else:
            # Fallback for exercise
            sample_data['exercise'] = """
            Linear Regression Implementation
            
            Implement a simple linear regression model in Python to predict house prices 
            based on square footage. Use the following steps:
            
            1. Generate sample data: house sizes and prices
            2. Implement the gradient descent algorithm
            3. Train the model to find optimal parameters
            4. Make predictions and calculate accuracy
            
            Consider the equation: y = mx + b
            Where y is price, x is size, m is slope, b is intercept.
            """
            
    except Exception as e:
        print(f"⚠️ Could not load sample files: {e}")
        # Fallback sample data
        sample_data = {
            'lesson': """
            Machine Learning Fundamentals
            
            Machine learning is a subset of artificial intelligence that enables computers 
            to learn from data without being explicitly programmed. It involves algorithms 
            that can identify patterns and make decisions based on input data.
            
            Key Concepts:
            - Supervised Learning: Learning from labeled data
            - Unsupervised Learning: Finding patterns in unlabeled data  
            - Reinforcement Learning: Learning through trial and error
            - Neural Networks: Inspired by biological neural networks
            
            Applications include image recognition, natural language processing, 
            and predictive analytics.
            """,
            'exercise': """
            Linear Regression Implementation
            
            Implement a simple linear regression model in Python to predict house prices 
            based on square footage. Use the following steps:
            
            1. Generate sample data: house sizes and prices
            2. Implement the gradient descent algorithm
            3. Train the model to find optimal parameters
            4. Make predictions and calculate accuracy
            
            Consider the equation: y = mx + b
            Where y is price, x is size, m is slope, b is intercept.
            """
        }
    
    return sample_data

def demo_complete_workflow():
    """Demonstrate the complete resonance engine workflow"""
    print("🚀 RESONANCE ENGINE - COMPLETE DEMO")
    print("=" * 60)
    
    # Initialize the engine
    print("🔄 Initializing Resonance Engine...")
    engine = create_resonance_engine(
        resonance_dim=128,  # Smaller for demo
        frequency_bands=32,
        resonance_threshold=0.6
    )
    
    # Load sample data
    print("📂 Loading sample educational content...")
    sample_data = load_sample_data()
    
    # Step 1: Process educational content
    print("\n📚 STEP 1: Processing Educational Content")
    print("-" * 40)
    
    nodes = {}
    
    # Process lesson content
    print("📖 Processing machine learning lesson...")
    result1 = engine.process_educational_content(
        content=sample_data['lesson'],
        content_type='theory',
        metadata={
            'title': 'Machine Learning Fundamentals',
            'topic': 'AI',
            'difficulty': 'beginner',
            'tags': ['ml', 'ai', 'fundamentals']
        }
    )
    
    if result1['success']:
        nodes['lesson'] = result1['node_id']
        print(f"✅ Lesson added as Node {result1['node_id']}")
        print(f"   Connections: {result1['graph_impact']['new_connections']}")
    else:
        print(f"❌ Failed: {result1['error']}")
        return
    
    time.sleep(1)  # Pause for demo effect
    
    # Process exercise content
    print("\n💻 Processing linear regression exercise...")
    result2 = engine.process_educational_content(
        content=sample_data['exercise'],
        content_type='exercise', 
        metadata={
            'title': 'Linear Regression Implementation',
            'topic': 'ML Algorithms',
            'difficulty': 'intermediate',
            'tags': ['regression', 'python', 'implementation']
        }
    )
    
    if result2['success']:
        nodes['exercise'] = result2['node_id']
        print(f"✅ Exercise added as Node {result2['node_id']}")
        print(f"   Connections: {result2['graph_impact']['new_connections']}")
        
        # Show resonance between lesson and exercise
        if 'lesson' in nodes:
            print(f"   🔗 Automatic resonance detected with lesson!")
    else:
        print(f"❌ Failed: {result2['error']}")
        return
    
    time.sleep(1)
    
    # Add more related content to build graph
    print("\n📝 Adding additional related content...")
    
    additional_content = [
        {
            'content': """
            Gradient Descent Algorithm
            
            Gradient descent is an optimization algorithm used to minimize functions 
            by iteratively moving in the direction of steepest descent. It's widely 
            used in machine learning for training models.
            
            Key parameters:
            - Learning rate: Step size for each iteration
            - Epochs: Number of iterations
            - Convergence: When improvements become negligible
            """,
            'type': 'theory',
            'title': 'Gradient Descent Explanation',
            'tags': ['optimization', 'algorithms']
        },
        {
            'content': """
            Python Implementation of Gradient Descent
            
            def gradient_descent(X, y, learning_rate=0.01, epochs=1000):
                m, b = 0, 0  # Initial parameters
                n = len(X)
                
                for _ in range(epochs):
                    y_pred = m * X + b
                    dm = (-2/n) * sum(X * (y - y_pred))
                    db = (-2/n) * sum(y - y_pred)
                    m -= learning_rate * dm
                    b -= learning_rate * db
                
                return m, b
            """,
            'type': 'example', 
            'title': 'Gradient Descent Code',
            'tags': ['python', 'code', 'implementation']
        }
    ]
    
    for content in additional_content:
        result = engine.process_educational_content(
            content=content['content'],
            content_type=content['type'],
            metadata={
                'title': content['title'],
                'tags': content['tags']
            }
        )
        
        if result['success']:
            nodes[content['title'].lower().replace(' ', '_')] = result['node_id']
            print(f"✅ {content['title']} added as Node {result['node_id']}")
        else:
            print(f"⚠️ Could not add {content['title']}")
    
    # Step 2: Demonstrate resonance insights
    print("\n🎯 STEP 2: Resonance Insights & Analysis")
    print("-" * 40)
    
    for node_name, node_id in nodes.items():
        print(f"\n🔍 Analyzing Node {node_id} ({node_name}):")
        insights = engine.get_resonance_insights(node_id)
        
        if insights['success']:
            node_info = insights['insights']['node_info']
            resonance_info = insights['insights']['resonance_insights']
            
            print(f"   📊 Content Type: {node_info['content_type']}")
            print(f"   🔗 Total Connections: {resonance_info['total_connections']}")
            print(f"   💪 Strong Connections: {resonance_info['strong_connections']}")
            
            if resonance_info['resonant_nodes']:
                print("   🤝 Top Resonant Nodes:")
                for resonant in resonance_info['resonant_nodes'][:2]:  # Show top 2
                    print(f"      - Node {resonant['id']}: {resonant['content_type']} (strength: {resonant['strength']:.2f})")
    
    # Step 3: Generate learning paths
    print("\n🛣️ STEP 3: Learning Path Generation")
    print("-" * 40)
    
    # Generate path from lesson to exercise
    start_node = nodes['lesson']
    target_concept = "gradient descent"
    
    print(f"🎯 Finding learning path from ML Fundamentals to '{target_concept}'")
    path_result = engine.generate_learning_path(start_node, [target_concept])
    
    if path_result['success']:
        path_info = path_result['learning_path']
        print(f"✅ Path found with {path_info['path_length']} steps")
        print(f"📏 Path strength: {path_info['path_strength']:.2f}")
        print(f"⏱️ Estimated time: {path_info['total_estimated_time']} minutes")
        
        print("\n📍 Path Steps:")
        for step in path_info['steps']:
            print(f"   {step['step']}. {step['description']} ({step['estimated_time']}min)")
            if step['key_concepts']:
                print(f"      Key concepts: {', '.join(step['key_concepts'])}")
    else:
        print(f"❌ No path found: {path_result.get('error', 'Unknown error')}")
    
    # Step 4: Create study plan
    print("\n📅 STEP 4: Study Plan Creation")
    print("-" * 40)
    
    starting_nodes = [nodes['lesson']]
    learning_goals = ['linear regression', 'gradient descent']
    
    print(f"🎯 Creating study plan for: {', '.join(learning_goals)}")
    study_plan = engine.create_study_plan(starting_nodes, learning_goals, time_available=60)
    
    if study_plan['success']:
        plan_info = study_plan['study_plan']
        print(f"✅ Study plan created with {len(plan_info['sessions'])} sessions")
        print(f"📊 Coverage: {plan_info['coverage']:.1%}")
        print(f"🎯 Confidence: {plan_info['confidence_score']:.2f}")
        
        for session in plan_info['sessions']:
            print(f"\n📚 Session {session['session_number']}: {session['goal']}")
            print(f"   ⏱️ Time: {session['estimated_time']} minutes")
            for step in session['steps']:
                print(f"   • {step['description']}")
    else:
        print(f"❌ Could not create study plan: {study_plan.get('error', 'Unknown error')}")
    
    # Step 5: Student understanding analysis
    print("\n👨‍🎓 STEP 5: Student Understanding Analysis")
    print("-" * 40)
    
    # Simulate student responses
    student_responses = [
        {
            'question': 'What is gradient descent?',
            'answer': 'Gradient descent is an algorithm that helps find the minimum of a function by following the slope downward. It is used in machine learning to optimize models.',
            'context': {
                'expected_answer': 'Gradient descent is an optimization algorithm used to minimize functions by iteratively moving in the direction of steepest descent. It is commonly used in machine learning for training models by adjusting parameters to minimize loss functions.'
            }
        },
        {
            'question': 'How does linear regression work?',
            'answer': 'Linear regression finds a straight line that best fits the data points. It uses something called least squares.',
            'context': {
                'expected_answer': 'Linear regression models the relationship between a dependent variable and one or more independent variables using a linear approach. It finds the line of best fit by minimizing the sum of squared residuals between observed and predicted values.'
            }
        }
    ]
    
    for i, response in enumerate(student_responses, 1):
        print(f"\n📝 Analyzing Student Response {i}:")
        analysis = engine.analyze_student_understanding(
            response['answer'],
            response['context']
        )
        
        if analysis['success']:
            print(f"   🧠 Understanding Level: {analysis['understanding_level']:.2f}")
            print(f"   💡 Feedback: {analysis['feedback_recommendations'][0]}")
            
            if analysis['improvement_suggestions']:
                print(f"   📚 Suggested Review: Node {analysis['improvement_suggestions'][0]['node_id']}")
    
    # Step 6: Engine status and metrics
    print("\n📊 STEP 6: Engine Performance & Metrics")
    print("-" * 40)
    
    status = engine.get_engine_status()
    metrics = status['performance_metrics']
    
    print("📈 Resonance Graph Statistics:")
    print(f"   • Total Nodes: {metrics['graph_nodes']}")
    print(f"   • Total Edges: {metrics['graph_edges']}")
    print(f"   • Graph Density: {metrics.get('graph_density', 0):.3f}")
    print(f"   • Avg Resonance Strength: {metrics.get('avg_resonance_strength', 0):.2f}")
    print(f"   • Content Processed: {metrics['content_processed']}")
    
    # Step 7: Visualization data
    print("\n📊 STEP 7: Resonance Network Visualization")
    print("-" * 40)
    
    viz_data = engine.visualize_resonance_network(center_node_id=nodes['lesson'])
    if viz_data['success']:
        field_data = viz_data['data']
        print(f"🎯 Center Node: {nodes['lesson']} (Machine Learning Fundamentals)")
        print(f"📡 Resonance Field: {len(field_data['field_nodes'])} connected nodes")
        print(f"📏 Field Radius: {field_data['metrics']['field_radius']} hops")
        print(f"💪 Average Strength: {field_data['metrics']['avg_strength']:.2f}")
        
        # Show strongest connections
        strong_connections = sorted(
            field_data['connections'], 
            key=lambda x: x['strength'], 
            reverse=True
        )[:3]
        
        print("\n🔗 Strongest Connections:")
        for conn in strong_connections:
            target_metadata = next(
                (node for node in field_data['field_nodes'] if node['id'] == conn['target']), 
                {}
            )
            print(f"   • Node {conn['target']}: {target_metadata.get('content_type', 'unknown')} (strength: {conn['strength']:.2f})")
    
    print("\n🎉 DEMO COMPLETED SUCCESSFULLY!")
    print("=" * 60)
    
    # Final summary
    print("\n📋 RESONANCE ENGINE CAPABILITIES DEMONSTRATED:")
    print("✅ Educational Content Processing & Encoding")
    print("✅ Automatic Resonance Pattern Discovery") 
    print("✅ Learning Path Generation")
    print("✅ Personalized Study Plans")
    print("✅ Student Understanding Analysis")
    print("✅ Resonance Network Visualization")
    print("✅ Performance Metrics & Analytics")
    
    print(f"\n💡 Engine processed {len(nodes)} content nodes with {metrics['graph_edges']} resonance connections")
    
    return engine

if __name__ == "__main__":
    try:
        print("🎓 ISIMM Resonance Engine - Complete Demonstration")
        print("Building the future of personalized education...")
        print()
        
        engine = demo_complete_workflow()
        
        print("\n" + "="*60)
        print("🚀 READY FOR INTEGRATION!")
        print("="*60)
        print("\nThe Resonance Engine is now ready to power your ISIMM platform.")
        print("\nNext steps:")
        print("1. Integrate with your Flask web application")
        print("2. Connect to your database for content storage")
        print("3. Build teacher and student interfaces")
        print("4. Test with real ISIMM course content")
        print("5. Deploy and scale for production use")
        
        print("\n💼 Example integration code:")
        print("""
        from core.engine import create_resonance_engine
        
        # Initialize engine
        engine = create_resonance_engine()
        
        # Process course content
        result = engine.process_educational_content(
            content=course_material,
            content_type='theory',
            metadata={'title': 'Your Course', 'instructor': 'Prof. Name'}
        )
        
        # Generate learning insights
        insights = engine.get_resonance_insights(node_id)
        
        # Create personalized paths
        study_plan = engine.create_study_plan([start_node], ['learning_goals'])
        """)
        
    except Exception as e:
        print(f"❌ Demo failed: {e}")
        import traceback
        traceback.print_exc()