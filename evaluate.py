"""Evaluate the detector on reproducible synthetic parking scenes."""
import random
from parking import demo,vision

def evaluate(seed=42, frames=30):
    rng=random.Random(seed)
    slots=demo.slots()
    ids=[s["id"] for s in slots]
    reference=demo.scene()
    tp=tn=fp=fn=0
    for _ in range(frames):
        ground_truth=set(rng.sample(ids,rng.randrange(len(ids)+1)))
        observations=vision.analyze(reference,demo.scene(ground_truth),slots)
        for s in observations:
            actual=s["id"] in ground_truth
            if actual and s["occupied"]:tp+=1
            elif actual:fn+=1
            elif s["occupied"]:fp+=1
            else:tn+=1
    total=tp+tn+fp+fn
    print("Synthetic evaluation only — not real-world accuracy")
    print(f"Frames: {frames}; space observations: {total}")
    print(f"TP={tp} TN={tn} FP={fp} FN={fn}")
    print(f"Accuracy: {(tp+tn)/total:.2%}")
    print(f"Precision: {tp/max(1,tp+fp):.2%}; Recall: {tp/max(1,tp+fn):.2%}")
if __name__=="__main__": evaluate()
