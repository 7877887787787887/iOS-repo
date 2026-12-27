#version 450
layout(location = 0) out vec4 color;
void main() {
    ivec2 cell = ivec2(gl_FragCoord.xy) / 8;
    color = ((cell.x ^ cell.y) & 1) == 0 ? vec4(1, 0, 0, 1) : vec4(0, 1, 0, 1);
}
