#include "alsa_controls.h"
#include <stdio.h>

int main(void) {
    int failures = 0;
    int result = j72s_set_audio_output(0, J72S_AUDIO_HEADPHONES);
    printf("headphones_route=%d\n", result); failures += result != 0;
    result = j72s_set_audio_output(0, J72S_AUDIO_SPEAKERS);
    printf("speakers_route=%d\n", result); failures += result != 0;
    result = j72s_set_capture_switch(0, false);
    printf("capture_off=%d\n", result); failures += result != 0;
    result = j72s_set_capture_switch(0, true);
    printf("capture_on=%d\n", result); failures += result != 0;
    return failures ? 1 : 0;
}
