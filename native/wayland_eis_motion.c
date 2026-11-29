/* Single approved motion or left click, only on a portal-provided EIS descriptor. */
#define _POSIX_C_SOURCE 200809L
#include <libei.h>
#include <linux/input-event-codes.h>
#include <poll.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

typedef int (*active_fn)(void);

static uint64_t now_ms(void)
{
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0)
        return 0;
    return (uint64_t)ts.tv_sec * 1000 + (uint64_t)ts.tv_nsec / 1000000;
}

static struct ei_region *matching_region(struct ei_device *device, const char *mapping,
                                         uint32_t width, uint32_t height, bool click)
{
    if (!device || ei_device_get_type(device) != EI_DEVICE_TYPE_VIRTUAL ||
        !ei_device_has_capability(device, EI_DEVICE_CAP_POINTER_ABSOLUTE) ||
        (click && !ei_device_has_capability(device, EI_DEVICE_CAP_BUTTON)))
        return NULL;
    /* A multi-region device cannot provide this deliberately narrow guarantee. */
    struct ei_region *region = ei_device_get_region(device, 0);
    if (!region || ei_device_get_region(device, 1))
        return NULL;
    const char *id = ei_region_get_mapping_id(region);
    if (!id || strcmp(id, mapping) != 0 ||
        ei_region_get_width(region) != width || ei_region_get_height(region) != height)
        return NULL;
    return region;
}

/* Return 0 only after a protocol roundtrip, not as proof of a visual outcome.
 * The caller owns fd; libei owns a duplicate. No keyboard API is used.
 */
static int perform(int fd, const char *mapping, uint32_t width, uint32_t height,
                   uint32_t x, uint32_t y, active_fn active, bool click)
{
    if (!mapping || !*mapping || !width || !height || x >= width || y >= height ||
        !active || !active())
        return 2;
    struct ei *context = ei_new_sender(NULL);
    if (!context)
        return 2;
    struct ei_device *device = NULL;
    struct ei_ping *ping = NULL;
    bool ready = false, sent = false, pong = false, disconnected = false;
    int result = 2;
    int duplicate = dup(fd);
    if (duplicate < 0)
        goto done;
    ei_configure_name(context, "ClawFedora single pointer motion");
    if (ei_setup_backend_fd(context, duplicate) != 0)
        goto done;

    const uint64_t deadline = now_ms() + 10000;
    struct pollfd pollfd = { .fd = ei_get_fd(context), .events = POLLIN };
    while (now_ms() < deadline && active()) {
        int count = poll(&pollfd, 1, 100);
        if (count < 0 || (pollfd.revents & (POLLERR | POLLHUP | POLLNVAL)))
            goto done;
        ei_dispatch(context);
        struct ei_event *event;
        unsigned int budget = 512;
        while ((event = ei_get_event(context)) != NULL) {
            if (!budget--) {
                ei_event_unref(event);
                goto done;
            }
            switch (ei_event_get_type(event)) {
            case EI_EVENT_SEAT_ADDED: {
                struct ei_seat *seat = ei_event_get_seat(event);
                if (seat && ei_seat_has_capability(seat, EI_DEVICE_CAP_POINTER_ABSOLUTE)) {
                    if (!click)
                        ei_seat_bind_capabilities(seat, EI_DEVICE_CAP_POINTER_ABSOLUTE, NULL);
                    else if (ei_seat_has_capability(seat, EI_DEVICE_CAP_BUTTON))
                        ei_seat_bind_capabilities(seat, EI_DEVICE_CAP_POINTER_ABSOLUTE,
                                                  EI_DEVICE_CAP_BUTTON, NULL);
                }
                break;
            }
            case EI_EVENT_DEVICE_RESUMED: {
                struct ei_device *candidate = ei_event_get_device(event);
                if (matching_region(candidate, mapping, width, height, click)) {
                    if (device && candidate != device)
                        disconnected = true;
                    else if (!device)
                        device = ei_device_ref(candidate);
                    ready = true;
                }
                break;
            }
            case EI_EVENT_DEVICE_PAUSED:
            case EI_EVENT_DEVICE_REMOVED:
                if (device && ei_event_get_device(event) == device)
                    disconnected = true;
                break;
            case EI_EVENT_SEAT_REMOVED:
            case EI_EVENT_DISCONNECT:
                disconnected = true;
                break;
            case EI_EVENT_PONG:
                if (ping && ei_event_pong_get_ping(event) == ping)
                    pong = true;
                break;
            default:
                break;
            }
            ei_event_unref(event);
        }
        if (disconnected || !active())
            goto done;
        if (ready && !ping) {
            /* First synchronize discovery before submitting the approved event. */
            ping = ei_new_ping(context);
            if (!ping)
                goto done;
            ei_ping(ping);
        } else if (pong && !sent) {
            struct ei_region *region = matching_region(device, mapping, width, height, click);
            if (!region || !active())
                goto done;
            double px = (double)ei_region_get_x(region) + x;
            double py = (double)ei_region_get_y(region) + y;
            if (ei_device_get_region_at(device, px, py) != region)
                goto done;
            ei_device_start_emulating(device, 1);
            ei_device_pointer_motion_absolute(device, px, py);
            ei_device_frame(device, ei_now(context));
            if (click) {
                if (!active()) {
                    ei_device_stop_emulating(device);
                    goto done;
                }
                /* Submit a complete press/release pair, with no held-button state. */
                ei_device_button_button(device, BTN_LEFT, true);
                ei_device_frame(device, ei_now(context));
                ei_device_button_button(device, BTN_LEFT, false);
                ei_device_frame(device, ei_now(context));
            }
            ei_device_stop_emulating(device);
            sent = true;
            pong = false;
            ei_ping_unref(ping);
            ping = ei_new_ping(context);
            if (!ping)
                goto done;
            ei_ping(ping);
        } else if (pong && sent) {
            result = 0;
            goto done;
        }
    }

done:
    if (ping)
        ei_ping_unref(ping);
    if (device)
        ei_device_unref(device);
    ei_unref(context);
    return result;
}

int clawfedora_eis_move(int fd, const char *mapping, uint32_t width, uint32_t height,
                        uint32_t x, uint32_t y, active_fn active)
{
    return perform(fd, mapping, width, height, x, y, active, false);
}

int clawfedora_eis_click(int fd, const char *mapping, uint32_t width, uint32_t height,
                         uint32_t x, uint32_t y, active_fn active)
{
    return perform(fd, mapping, width, height, x, y, active, true);
}
