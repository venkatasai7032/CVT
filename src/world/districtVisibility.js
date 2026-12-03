// Keep distant city blocks out of the render and shadow passes.
// Distances are intentionally asymmetric: the camera looks mostly down -Z.
export class DistrictVisibility {
  constructor({ ahead = 240, behind = 100 } = {}) {
    this.ahead = ahead;
    this.behind = behind;
    this.items = [];
  }
  add(object, z) { this.items.push({ object, z }); }
  update(focusZ) {
    for (const { object, z } of this.items) {
      object.visible = z >= focusZ - this.ahead && z <= focusZ + this.behind;
    }
  }
}
