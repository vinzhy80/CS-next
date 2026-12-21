#define _GNU_SOURCE
#include <dlfcn.h>
#include <semaphore.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <stdint.h>
#include <stdarg.h>

/* Minimal declarations to avoid fcntl.h/sys/types.h kernel header dependency */
struct flock {
    short l_type;
    short l_whence;
    off_t l_start;
    off_t l_len;
    pid_t l_pid;
};

#define F_WRLCK 1
#define F_UNLCK 0
#define F_SETLK 6
#define F_SETLKW 7

extern int fcntl(int fd, int cmd, struct flock *lock);

#define MAX_SEMAPHORES 1024

typedef struct {
    int fd;
    int value;
    char path[4096];
    int valid;
} sem_entry_t;

static sem_entry_t semaphores[MAX_SEMAPHORES];
static char sem_dir[4096];

static void init_dir(void) {
    const char *d = getenv("CSNEXT_SEM_DIR");
    if (!d || !*d) d = getenv("TMPDIR");
    if (!d || !*d) d = "/tmp";
    snprintf(sem_dir, sizeof(sem_dir), "%s/csnext_sem", d);
    mkdir(sem_dir, 0700);
}

static int find_free_slot(void) {
    for (int i = 0; i < MAX_SEMAPHORES; i++) {
        if (!semaphores[i].valid) return i;
    }
    return -1;
}

typedef sem_t *(*real_sem_open_t)(const char *, int, ...);
typedef int (*real_sem_close_t)(sem_t *);
typedef int (*real_sem_unlink_t)(const char *);
typedef int (*real_sem_wait_t)(sem_t *);
typedef int (*real_sem_post_t)(sem_t *);
typedef int (*real_sem_trywait_t)(sem_t *);
typedef int (*real_sem_getvalue_t)(sem_t *, int *);

static real_sem_open_t r_sem_open;
static real_sem_close_t r_sem_close;
static real_sem_unlink_t r_sem_unlink;
static real_sem_wait_t r_sem_wait;
static real_sem_post_t r_sem_post;
static real_sem_trywait_t r_sem_trywait;
static real_sem_getvalue_t r_sem_getvalue;

__attribute__((constructor))
static void init(void) {
    init_dir();
    r_sem_open = (real_sem_open_t)dlsym(RTLD_NEXT, "sem_open");
    r_sem_close = (real_sem_close_t)dlsym(RTLD_NEXT, "sem_close");
    r_sem_unlink = (real_sem_unlink_t)dlsym(RTLD_NEXT, "sem_unlink");
    r_sem_wait = (real_sem_wait_t)dlsym(RTLD_NEXT, "sem_wait");
    r_sem_post = (real_sem_post_t)dlsym(RTLD_NEXT, "sem_post");
    r_sem_trywait = (real_sem_trywait_t)dlsym(RTLD_NEXT, "sem_trywait");
    r_sem_getvalue = (real_sem_getvalue_t)dlsym(RTLD_NEXT, "sem_getvalue");
}

static char *sem_path(const char *name, char *buf, size_t buflen) {
    const char *n = name;
    while (*n == '/') n++;
    snprintf(buf, buflen, "%s/%s", sem_dir, n);
    return buf;
}

sem_t *sem_open(const char *name, int oflag, ...) {
    init_dir();

    va_list ap;
    va_start(ap, oflag);
    mode_t mode = va_arg(ap, mode_t);
    unsigned int value = va_arg(ap, unsigned int);
    va_end(ap);

    sem_t *s = r_sem_open(name, oflag, mode, value);
    if (s != SEM_FAILED) return s;

    int slot = find_free_slot();
    if (slot < 0) { errno = ENOSPC; return SEM_FAILED; }

    sem_entry_t *e = &semaphores[slot];
    char path[4096];
    sem_path(name, path, sizeof(path));

    int create = (oflag & O_CREAT) != 0;
    int excl = (oflag & O_EXCL) != 0;

    if (create) {
        if (excl) {
            e->fd = open(path, O_CREAT | O_EXCL | O_RDWR, mode);
        } else {
            e->fd = open(path, O_CREAT | O_RDWR, mode);
        }
        if (e->fd < 0) {
            e->valid = 0;
            if (excl) errno = EEXIST;
            else errno = ENOENT;
            return SEM_FAILED;
        }
        char buf[32];
        int len = snprintf(buf, sizeof(buf), "%u", value);
        lseek(e->fd, 0, SEEK_SET);
        ftruncate(e->fd, 0);
        write(e->fd, buf, len);
        e->value = (int)value;
    } else {
        e->fd = open(path, O_RDWR);
        if (e->fd < 0) {
            e->valid = 0;
            errno = ENOENT;
            return SEM_FAILED;
        }
        char buf[32];
        ssize_t nread = read(e->fd, buf, sizeof(buf) - 1);
        if (nread > 0) {
            buf[nread] = '\0';
            e->value = atoi(buf);
        } else {
            e->value = 0;
        }
    }

    e->valid = 1;
    return (sem_t *)(intptr_t)(slot + 1);
}

int sem_close(sem_t *sem) {
    int slot = (intptr_t)sem - 1;
    if (slot < 0 || slot >= MAX_SEMAPHORES || !semaphores[slot].valid) {
        errno = EINVAL;
        return -1;
    }
    sem_entry_t *e = &semaphores[slot];
    close(e->fd);
    e->valid = 0;
    return 0;
}

int sem_unlink(const char *name) {
    init_dir();
    char path[4096];
    sem_path(name, path, sizeof(path));
    unlink(path);
    return 0;
}

static int do_sem_wait(sem_t *sem, int blocking) {
    int slot = (intptr_t)sem - 1;
    if (slot < 0 || slot >= MAX_SEMAPHORES || !semaphores[slot].valid) {
        errno = EINVAL;
        return -1;
    }
    sem_entry_t *e = &semaphores[slot];

    struct flock lock;
    memset(&lock, 0, sizeof(lock));
    lock.l_type = F_WRLCK;
    lock.l_whence = SEEK_SET;
    lock.l_start = 0;
    lock.l_len = 0;

    while (1) {
        int rc = blocking ? fcntl(e->fd, F_SETLKW, &lock) : fcntl(e->fd, F_SETLK, &lock);
        if (rc != 0) return -1;

        if (e->value > 0) {
            e->value--;
            lseek(e->fd, 0, SEEK_SET);
            ftruncate(e->fd, 0);
            char buf[32];
            int len = snprintf(buf, sizeof(buf), "%d", e->value);
            write(e->fd, buf, len);
            lock.l_type = F_UNLCK;
            fcntl(e->fd, F_SETLK, &lock);
            return 0;
        } else {
            lock.l_type = F_UNLCK;
            fcntl(e->fd, F_SETLK, &lock);
            if (!blocking) { errno = EAGAIN; return -1; }
            usleep(1000);
        }
    }
}

int sem_wait(sem_t *sem) {
    return do_sem_wait(sem, 1);
}

int sem_trywait(sem_t *sem) {
    return do_sem_wait(sem, 0);
}

int sem_post(sem_t *sem) {
    int slot = (intptr_t)sem - 1;
    if (slot < 0 || slot >= MAX_SEMAPHORES || !semaphores[slot].valid) {
        errno = EINVAL;
        return -1;
    }
    sem_entry_t *e = &semaphores[slot];

    struct flock lock;
    memset(&lock, 0, sizeof(lock));
    lock.l_type = F_WRLCK;
    lock.l_whence = SEEK_SET;
    lock.l_start = 0;
    lock.l_len = 0;

    if (fcntl(e->fd, F_SETLKW, &lock) != 0) return -1;

    e->value++;
    lseek(e->fd, 0, SEEK_SET);
    ftruncate(e->fd, 0);
    char buf[32];
    int len = snprintf(buf, sizeof(buf), "%d", e->value);
    write(e->fd, buf, len);

    lock.l_type = F_UNLCK;
    fcntl(e->fd, F_SETLK, &lock);
    return 0;
}

int sem_getvalue(sem_t *sem, int *sval) {
    int slot = (intptr_t)sem - 1;
    if (slot < 0 || slot >= MAX_SEMAPHORES || !semaphores[slot].valid) {
        errno = EINVAL;
        return -1;
    }
    *sval = semaphores[slot].value;
    return 0;
}
