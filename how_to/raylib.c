#include <raylib.h>

int sw = 1920;
int sh = 1080;

int main() {
    InitWindow(sw, sh, "title");
    while (!WindowShouldClose()) {
        BeginDrawing();
          DrawFPS(600, 600);
          DrawText("ciao", 800, 800, 12, RED);
          if (IsKeyPressed(KEY_N)) {
              
          }
        EndDrawing();
    }
    CloseWindow();
    return 0;
}
