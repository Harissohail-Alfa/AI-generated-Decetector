import re
from collections import Counter
from math import log

def analyze_text_for_ai(text):
    """
    Analyze text to determine if it's AI-generated or human-written.
    Returns a dict with ai_percentage (0-100) and confidence.
    """
    if not text or len(text.strip()) < 50:
        return {"ai_percentage": 0, "human_percentage": 100, "confidence": 30}
    
    # Calculate various metrics
    sentences = [s.strip() for s in re.split(r'[.!?]+', text) if s.strip()]
    words = text.lower().split()
    
    if not sentences or not words:
        return {"ai_percentage": 0, "human_percentage": 100, "confidence": 30}
    
    # Metrics
    avg_sentence_length = len(words) / len(sentences)
    avg_word_length = sum(len(w) for w in words) / len(words)
    
    # Vocabulary diversity
    unique_words = len(set(words))
    vocab_diversity = unique_words / len(words)
    
    # Punctuation patterns
    exclamation_marks = text.count('!')
    question_marks = text.count('?')
    contractions = len(re.findall(r"\b(can't|won't|don't|isn't|aren't|i'm|you're|we're|they're|it's|that's|what's|where's|how's|who's)\b", text.lower()))
    
    # Comprehensive AI phrases and patterns (expanded)
    ai_phrases = [
        r'\bas an (ai|artificial intelligence|assistant|language model)\b',
        r'\bprovide\s+you\s+with',
        r'\blet\s+me\s+(help|explain|clarify|assist)',
        r'\ball\s+in\s+all',
        r'\bin\s+conclusion',
        r'\bfurthermore',
        r'\badditionally',
        r'\bto\s+summarize',
        r'\bstep\s+by\s+step',
        r'\bi\s+understand\s+your',
        r'\bhope\s+this\s+(helps|answer)',
        r'\bfeel\s+free\s+to',
        r'\bcan\s+help\s+with',
        r'\blooking\s+forward',
        r'\bplease\s+let\s+me',
        r'\bwould\s+be\s+happy',
        r'\bdon\'?t\s+hesitate',
        r'\bfor\s+any\s+questions',
        r'\bif\s+you\s+have\s+any',
    ]
    ai_phrase_count = sum(len(re.findall(phrase, text.lower())) for phrase in ai_phrases)
    
    # Vague qualifiers (AI uses many of these)
    vague_qualifiers = [
        r'\bmay\b', r'\bmight\b', r'\bcould\s+potentially\b', r'\bpossibly\b',
        r'\bapparently\b', r'\bseemingly\b', r'\bpresumably\b', r'\bargurably\b',
        r'\bperhaps\b', r'\blikely\b', r'\bpotentially\b', r'\bone\s+could\b',
        r'\bcan\s+be\b', r'\btend\s+to\b', r'\bit\s+appears\b'
    ]
    vague_count = sum(len(re.findall(qualifier, text.lower())) for qualifier in vague_qualifiers)
    
    # Emotional language (more in human writing)
    emotional_words = [
        'feel', 'felt', 'love', 'hate', 'amazing', 'terrible', 'beautiful', 'ugly',
        'happy', 'sad', 'angry', 'scared', 'nervous', 'excited', 'disappointed',
        'horrible', 'wonderful', 'awful', 'fantastic', 'ugh', 'yay', 'omg',
        'seriously', 'honestly', 'actually', 'really', 'very'
    ]
    emotional_count = sum(len(re.findall(rf'\b{word}\b', text.lower())) for word in emotional_words)
    
    # Personal pronouns and first-person references (human)
    personal_pronouns = len(re.findall(r'\b(i|me|my|we|us|our|you|your)\b', text.lower()))
    
    # Repetition (AI tends to repeat structures more)
    first_words_of_sentences = [s.split()[0] for s in sentences if s.split()]
    repeated_starters = len([w for w in first_words_of_sentences if first_words_of_sentences.count(w) > 2])
    
    # Formal transitions and connectors (overused in AI)
    formal_connectors = len(re.findall(
        r'\b(therefore|thus|hence|consequently|moreover|nevertheless|however|likewise|meanwhile)\b',
        text.lower()
    ))
    
    # Perfect capitalization and structure (AI tends to be perfect)
    improper_caps = len(re.findall(r'\b[a-z]+[A-Z]+\w*\b', text))  # camelCase usage
    all_caps_words = len(re.findall(r'\b[A-Z]{2,}\b', text))  # ALL CAPS words
    
    # Calculate AI score (starts at 0, not 50)
    ai_score = 0
    
    # Sentence structure consistency (AI: very consistent, Human: varied)
    # AI tends to keep sentences between 15-25 words
    if 15 <= avg_sentence_length <= 25:
        ai_score += 20
    elif avg_sentence_length < 10 or avg_sentence_length > 35:
        ai_score -= 10  # Very short or very long suggests human
    
    # Word length consistency (AI uses balanced word lengths)
    if 4.5 <= avg_word_length <= 5.5:
        ai_score += 15
    
    # Vocab diversity (AI: moderate 0.4-0.7, Human: varies wildly)
    if 0.4 <= vocab_diversity <= 0.7:
        ai_score += 15
    elif vocab_diversity < 0.3 or vocab_diversity > 0.8:
        ai_score -= 10
    
    # AI phrases (strong indicator)
    ai_score += min(ai_phrase_count * 8, 40)
    
    # Vague qualifiers (AI uses many)
    vague_score = min(vague_count * 3, 30)
    ai_score += vague_score
    
    # Emotional language (strong human indicator - subtract heavily)
    if emotional_count > 3:
        ai_score -= min(emotional_count * 3, 25)
    
    # Personal pronouns (human indicator)
    pronouns_percentage = (personal_pronouns / len(words)) * 100 if words else 0
    if pronouns_percentage > 3:
        ai_score -= 15  # Lots of "I", "my", etc. = human
    
    # Exclamation marks (more human)
    if exclamation_marks > len(sentences) * 0.05:
        ai_score -= 10
    
    # Contractions (more human)
    contractions_percentage = (contractions / len(sentences)) * 100 if sentences else 0
    if contractions_percentage > 10:
        ai_score -= 15
    
    # Sentence starter repetition (AI trait)
    if repeated_starters > len(sentences) * 0.25:
        ai_score += 20
    
    # Formal connectors overuse (AI trait)
    connector_percentage = (formal_connectors / len(sentences)) * 100 if sentences else 0
    if connector_percentage > 15:
        ai_score += 15
    
    # Improper capitalization (human - typos/style)
    if improper_caps > 2:
        ai_score -= 10
    
    # Calculate final percentage (0-100 range)
    # More aggressive scaling for AI detection
    # If we have strong AI signals, push score higher
    if ai_score > 20:
        ai_percentage = max(0, min(100, 60 + (ai_score * 1.5)))
    else:
        ai_percentage = max(0, min(100, 50 + (ai_score * 1.2)))
    
    # Confidence (based on text length and strength of signals)
    confidence = min(95, 50 + (len(text) / 100) + abs(ai_score) * 0.6)
    confidence = min(100, max(30, confidence))
    
    return {
        "ai_percentage": round(ai_percentage),
        "human_percentage": round(100 - ai_percentage),
        "confidence": round(confidence),
        "metrics": {
            "avg_sentence_length": round(avg_sentence_length, 2),
            "avg_word_length": round(avg_word_length, 2),
            "vocab_diversity": round(vocab_diversity, 2),
            "ai_phrases_found": ai_phrase_count,
            "vague_qualifiers": vague_count,
            "emotional_words": emotional_count,
            "contractions": contractions,
            "formal_connectors": formal_connectors
        }
    }
