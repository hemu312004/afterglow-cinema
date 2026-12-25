const assert=require('node:assert/strict');
const {clamp,formatTime,validRange,episodeNeighbours}=require('../player.js');
assert.equal(clamp(-20,0,8),0);assert.equal(clamp(20,0,8),8);assert.equal(clamp(4,0,8),4);
assert.equal(formatTime(1.9),'0:01');assert.equal(formatTime(61),'1:01');assert.equal(formatTime(3601),'1:00:01');assert.equal(formatTime(NaN),'0:00');
assert(validRange({start:0,end:3},8));assert(!validRange({start:3,end:2},8));assert(!validRange({start:7,end:9},8));assert(!validRange(null,8));
const a={id:'a',title:'A'},b={id:'b',title:'B'},c={id:'c',title:'C'};
assert.deepEqual(episodeNeighbours([a,b,c],'a'),{previous:null,next:b});assert.deepEqual(episodeNeighbours([a,b,c],'b'),{previous:a,next:c});assert.deepEqual(episodeNeighbours([a,b,c],'c'),{previous:b,next:null});assert.deepEqual(episodeNeighbours([a,b,c],'x'),{previous:null,next:null});assert.deepEqual(episodeNeighbours([null,{id:'bad'},a,b],'a'),{previous:null,next:b});
console.log('All deterministic seek bounds, time format, range and episode navigation tests passed');
