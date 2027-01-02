// SPDX-License-Identifier: GPL-2.0-only
/*
 * Driver for the simulated quantum device that our patched Virtax gives a
 * machine: /dev/qpu0. A program writes one request and reads its answer.
 *
 * The write returns when the device has answered. That can take long: a random
 * request may have the whole machine saved and copied before it is answered.
 * docs/INTERFACES.md, section 1, lists the requests. The driver does not read
 * them: it only passes bytes between the program and the device.
 */
#define pr_fmt(fmt) KBUILD_MODNAME ": " fmt

#include <linux/completion.h>
#include <linux/fs.h>
#include <linux/miscdevice.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/scatterlist.h>
#include <linux/slab.h>
#include <linux/uaccess.h>
#include <linux/virtio.h>
#include <linux/virtio_config.h>

/* Not assigned by the virtio specification: private to this project. */
#define QPU_VIRTIO_ID 0x3f

/* Five little-endian u32 (what, three numbers, length of text), then text. */
#define QPU_ASK_HEAD 20
/* The longest text of a request is 4096 bytes: the device refuses more. */
#define QPU_ASK_MOST (QPU_ASK_HEAD + 4096)
#define QPU_ANSWER_MOST (64 * 1024)

/* What the device writes: 0 or an error number, then text of this length. */
struct qpu_answer {
	__le32 error;
	__le32 length;
	char text[];
};

/* The device. Both buffers are shared with it while a request is open. */
struct qpu {
	struct miscdevice misc;
	struct virtqueue *vq;
	struct mutex lock;	/* one request in the device at a time */
	struct completion done;
	bool open;		/* the device still holds the two buffers */
	void *ask;
	struct qpu_answer *answer;
};

/* What one open file reads back: the answer to its own last request. */
struct qpu_file {
	struct qpu *qpu;
	struct mutex lock;
	char *text;
	size_t length;
};

/* The interrupt: the device has given the buffers back. */
static void qpu_answered(struct virtqueue *vq)
{
	struct qpu *qpu = vq->vdev->priv;
	unsigned int length;

	while (virtqueue_get_buf(vq, &length))
		complete(&qpu->done);
}

/*
 * Waits for the request the device holds. A program killed while it waits
 * leaves it there, and whoever comes next waits for it first: the buffers are
 * the device's until it answers.
 */
static int qpu_settle(struct qpu *qpu)
{
	int error;

	if (!qpu->open)
		return 0;
	error = wait_for_completion_killable(&qpu->done);
	if (!error)
		qpu->open = false;
	return error;
}

/* Gives the request to the device and waits for the answer. Returns 0 when the
 * device has answered, also with an error: qpu_take() reads that. */
static int qpu_submit(struct qpu *qpu, size_t length)
{
	struct scatterlist ask, answer, *both[] = { &ask, &answer };
	int error;

	/* A device that ends a request without an answer leaves this one. */
	qpu->answer->error = cpu_to_le32(EIO);
	qpu->answer->length = 0;
	sg_init_one(&ask, qpu->ask, length);
	sg_init_one(&answer, qpu->answer, QPU_ANSWER_MOST);
	error = virtqueue_add_sgs(qpu->vq, both, 1, 1, qpu, GFP_KERNEL);
	if (error)
		return error;
	qpu->open = true;
	virtqueue_kick(qpu->vq);
	return qpu_settle(qpu);
}

/* Takes the answer out of the device's buffer, for the file that asked. */
static int qpu_take(struct qpu *qpu, struct qpu_file *file)
{
	u32 error = le32_to_cpu(qpu->answer->error);
	u32 length = le32_to_cpu(qpu->answer->length);
	char *text;

	if (error)
		return error < MAX_ERRNO ? -(int)error : -EIO;
	if (length > QPU_ANSWER_MOST - sizeof(*qpu->answer))
		return -EIO;
	text = kvmemdup(qpu->answer->text, length, GFP_KERNEL);
	if (length && !text)
		return -ENOMEM;
	file->text = text;
	file->length = length;
	return 0;
}

/* One whole request: settles an older one, copies, submits, takes the answer. */
static int qpu_call(struct qpu_file *file, const char __user *from, size_t length)
{
	struct qpu *qpu = file->qpu;
	int error;

	error = mutex_lock_killable(&qpu->lock);
	if (error)
		return error;
	error = qpu_settle(qpu);
	if (!error && copy_from_user(qpu->ask, from, length))
		error = -EFAULT;
	if (!error)
		error = qpu_submit(qpu, length);
	if (!error)
		error = qpu_take(qpu, file);
	mutex_unlock(&qpu->lock);
	return error;
}

/* Each write is one request. It drops the older answer of this file, and sets
 * the position back, so that the next read begins at the new answer. */
static ssize_t qpu_write(struct file *filp, const char __user *from,
			 size_t length, loff_t *at)
{
	struct qpu_file *file = filp->private_data;
	int error;

	if (length < QPU_ASK_HEAD || length > QPU_ASK_MOST)
		return -EINVAL;
	error = mutex_lock_killable(&file->lock);
	if (error)
		return error;
	kvfree(file->text);
	file->text = NULL;
	file->length = 0;
	*at = 0;
	error = qpu_call(file, from, length);
	mutex_unlock(&file->lock);
	return error ? error : length;
}

/* Reads the answer to the last request, in as many parts as the program likes. */
static ssize_t qpu_read(struct file *filp, char __user *to, size_t length,
			loff_t *at)
{
	struct qpu_file *file = filp->private_data;
	ssize_t got;

	got = mutex_lock_killable(&file->lock);
	if (got)
		return got;
	got = simple_read_from_buffer(to, length, at, file->text, file->length);
	mutex_unlock(&file->lock);
	return got;
}

static int qpu_open(struct inode *inode, struct file *filp)
{
	struct miscdevice *misc = filp->private_data;	/* set by misc_open() */
	struct qpu_file *file = kzalloc(sizeof(*file), GFP_KERNEL);

	if (!file)
		return -ENOMEM;
	file->qpu = container_of(misc, struct qpu, misc);
	mutex_init(&file->lock);
	filp->private_data = file;
	return 0;
}

static int qpu_release(struct inode *inode, struct file *filp)
{
	struct qpu_file *file = filp->private_data;

	kvfree(file->text);
	kfree(file);
	return 0;
}

static const struct file_operations qpu_fops = {
	.owner = THIS_MODULE,
	.open = qpu_open,
	.release = qpu_release,
	.write = qpu_write,
	.read = qpu_read,
};

static void qpu_free(struct qpu *qpu)
{
	kfree(qpu->answer);
	kfree(qpu->ask);
	kfree(qpu);
}

static struct qpu *qpu_alloc(void)
{
	struct qpu *qpu = kzalloc(sizeof(*qpu), GFP_KERNEL);

	if (!qpu)
		return NULL;
	mutex_init(&qpu->lock);
	init_completion(&qpu->done);
	qpu->ask = kmalloc(QPU_ASK_MOST, GFP_KERNEL);
	qpu->answer = kmalloc(QPU_ANSWER_MOST, GFP_KERNEL);
	if (!qpu->ask || !qpu->answer) {
		qpu_free(qpu);
		return NULL;
	}
	qpu->misc.minor = MISC_DYNAMIC_MINOR;
	qpu->misc.name = "qpu0";
	qpu->misc.fops = &qpu_fops;
	return qpu;
}

/* Linux found the device: makes its queue, and then the file /dev/qpu0. The
 * device must be ready before a program can open the file. */
static int qpu_probe(struct virtio_device *vdev)
{
	struct qpu *qpu = qpu_alloc();
	int error;

	if (!qpu)
		return -ENOMEM;
	vdev->priv = qpu;
	qpu->vq = virtio_find_single_vq(vdev, qpu_answered, "requests");
	if (IS_ERR(qpu->vq)) {
		error = PTR_ERR(qpu->vq);
		goto free;
	}
	virtio_device_ready(vdev);
	error = misc_register(&qpu->misc);
	if (error)
		goto stop;
	return 0;
stop:
	virtio_reset_device(vdev);
	vdev->config->del_vqs(vdev);
free:
	qpu_free(qpu);
	return error;
}

/* Open files hold the module, and the driver cannot be unbound by hand, so
 * nothing uses the device any more when it is removed. */
static void qpu_remove(struct virtio_device *vdev)
{
	struct qpu *qpu = vdev->priv;

	misc_deregister(&qpu->misc);
	virtio_reset_device(vdev);
	vdev->config->del_vqs(vdev);
	qpu_free(qpu);
}

static const struct virtio_device_id qpu_ids[] = {
	{ QPU_VIRTIO_ID, VIRTIO_DEV_ANY_ID },
	{ 0 },
};
MODULE_DEVICE_TABLE(virtio, qpu_ids);

static struct virtio_driver qpu_driver = {
	.driver.name = KBUILD_MODNAME,
	.driver.suppress_bind_attrs = true,
	.id_table = qpu_ids,
	.probe = qpu_probe,
	.remove = qpu_remove,
};
module_virtio_driver(qpu_driver);

MODULE_DESCRIPTION("Simulated quantum device for Virtax machines");
MODULE_AUTHOR("Team Spirit");
MODULE_LICENSE("GPL");
