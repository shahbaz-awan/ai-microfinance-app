try:
    from deepface import DeepFace
    import chromadb
    import numpy as np
    import os
    AI_AVAILABLE = True
except ImportError as e:
    print(f"AI Library Error: {e}")
    AI_AVAILABLE = False

if AI_AVAILABLE:
    # Initialize ChromaDB
    CHROMA_DB_PATH = "./chroma_db"
    try:
        client = chromadb.PersistentClient(path=CHROMA_DB_PATH)
        collection = client.get_or_create_collection(name="faces")
        print("DeepFace (ArcFace) & ChromaDB initialized successfully.")
    except Exception as e:
        print(f"AI Init Error: {e}")
        AI_AVAILABLE = False

def add_face_embedding(cnic: str, image_path: str):
    """
    Generates a face embedding using DeepFace (ArcFace) and stores it in ChromaDB.
    """
    if not AI_AVAILABLE:
        raise Exception("AI feature is unavailable.")

    try:
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Image not found at {image_path}")

        # Generate embedding using ArcFace
        # enforce_detection=True ensures we only add embeddings if a face is clear
        embedding_objs = DeepFace.represent(
            img_path=image_path, 
            model_name="ArcFace", 
            detector_backend="opencv", # Reliable and fast
            enforce_detection=True
        )

        if not embedding_objs:
            raise Exception("No face detected in the image.")

        # If multiple faces detected, use the most prominent one
        embedding = embedding_objs[0]["embedding"]

        # Store in Vector DB
        collection.upsert(
            ids=[cnic],
            embeddings=[embedding],
            metadatas=[{"cnic": cnic, "image_path": image_path}]
        )
        
        print(f"Successfully stored ArcFace embedding for CNIC {cnic}")
        return True

    except Exception as e:
        print(f"Error processing face embedding: {str(e)}")
        raise e

def verify_transaction(cnic: str, image_path: str):
    """
    Verifies user identity and emotion for a transaction.
    """
    if not AI_AVAILABLE:
        raise Exception("AI feature is unavailable.")

    try:
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Image not found at {image_path}")

        # 1. Identify User (Face Matching)
        # Generate current embedding
        embedding_objs = DeepFace.represent(
            img_path=image_path, 
            model_name="ArcFace", 
            detector_backend="opencv",
            enforce_detection=True
        )

        if not embedding_objs:
            return {"verified": False, "message": "No face detected in camera feed", "emotion": "unknown"}

        current_embedding = embedding_objs[0]["embedding"]

        # 2. Retrieve stored embedding
        results = collection.get(ids=[cnic], include=["embeddings"])
        
        if len(results['embeddings']) == 0:
            return {"verified": False, "message": "User face verification data not found", "emotion": "unknown"}
            
        stored_embedding = results['embeddings'][0]
        
        # Calculate Similarity
        # DeepFace ArcFace uses Cosine similarity by default
        a = np.array(current_embedding)
        b = np.array(stored_embedding)
        
        # Cosine distance = 1 - cosine_similarity
        dot_product = np.float64(np.dot(a, b))
        norm_a = np.float64(np.linalg.norm(a))
        norm_b = np.float64(np.linalg.norm(b))
        cosine_sim = float(dot_product / (norm_a * norm_b))
        
        # ArcFace Cosine Threshold: > 0.68 is usually safe for high confidence
        THRESHOLD = 0.65 
        
        if cosine_sim < THRESHOLD:
            return {
                "verified": False, 
                "message": f"Identity verification failed (Similarity: {cosine_sim:.2f})", 
                "emotion": "unknown",
                "confidence": float(cosine_sim)
            }

        # 3. Emotion Detection
        try:
            analysis = DeepFace.analyze(
                img_path=image_path, 
                actions=['emotion'], 
                detector_backend='opencv',
                enforce_detection=False
            )
            detected_emotion = analysis[0]['dominant_emotion']
        except Exception as e:
            print(f"Emotion Analysis Error: {e}")
            detected_emotion = "neutral" 
        
        # Security Check: Block if Fearful or Angry (potential duress)
        if detected_emotion in ["fear", "angry"]:
             return {
                "verified": False, 
                "message": "Transaction blocked: Unsafe environment or duress detected", 
                "emotion": detected_emotion,
                "confidence": float(cosine_sim)
            }
            
        return {
            "verified": True, 
            "message": "Verification successful", 
            "emotion": detected_emotion,
            "confidence": float(cosine_sim)
        }

    except Exception as e:
        print(f"Verification Error: {e}")
        # If face detection fails here, return a clear message
        if "Face could not be detected" in str(e):
            return {"verified": False, "message": "Face could not be detected. Please look at the camera.", "emotion": "unknown"}
        raise e
