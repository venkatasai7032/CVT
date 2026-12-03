const KEY='vice-patrol-progress-v1';
export const emptyProgress = () => ({ casesClosed:0, valueProtected:0, bestTimes:{} });
function normalize(value) {
 const progress=emptyProgress();
 if (!value || typeof value !== 'object') return progress;
 for (const key of ['casesClosed','valueProtected']) {
  if (Number.isFinite(value[key]) && value[key]>=0) progress[key]=Math.floor(value[key]);
 }
 if (value.bestTimes && typeof value.bestTimes === 'object') {
  for(const [id,time] of Object.entries(value.bestTimes)) if(Number.isFinite(time)&&time>=0) progress.bestTimes[id]=time;
 }
 return progress;
}
export function loadProgress(storage) {
 try { return normalize(JSON.parse(storage?.getItem(KEY) ?? 'null')); } catch { return emptyProgress(); }
}
export function saveProgress(storage, progress) {
 try { storage?.setItem(KEY,JSON.stringify(normalize(progress))); return !!storage; } catch { return false; }
}
export function recordVictory(progress, id, elapsed, value) {
 const next=normalize(progress);
 if(typeof id!=='string'||!id||!Number.isFinite(elapsed)||elapsed<0||!Number.isFinite(value)||value<0) return next;
 next.casesClosed++;next.valueProtected+=Math.floor(value);
 if(next.bestTimes[id]===undefined||elapsed<next.bestTimes[id]) next.bestTimes[id]=elapsed;
 return next;
}
