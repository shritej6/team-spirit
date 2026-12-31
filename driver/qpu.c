// SPDX-License-Identifier: GPL-2.0-only
/*
 * Driver for the simulated quantum device that our patched Virtax gives a
 * machine. This version registers with the virtio bus only. The device does
 * not exist yet, so probe refuses to run rather than pretend to serve it.
 */
#define pr_fmt(fmt) KBUILD_MODNAME ": " fmt

#include <linux/module.h>
#include <linux/virtio.h>

/* Not assigned by the virtio specification: private to this project. */
#define QPU_VIRTIO_ID 0x3f

static int qpu_probe(struct virtio_device *vdev)
{
	dev_err(&vdev->dev, "this driver version cannot serve a device yet\n");
	return -EOPNOTSUPP;
}

static void qpu_remove(struct virtio_device *vdev)
{
}

static const struct virtio_device_id qpu_ids[] = {
	{ QPU_VIRTIO_ID, VIRTIO_DEV_ANY_ID },
	{ 0 },
};
MODULE_DEVICE_TABLE(virtio, qpu_ids);

static struct virtio_driver qpu_driver = {
	.driver.name = KBUILD_MODNAME,
	.id_table = qpu_ids,
	.probe = qpu_probe,
	.remove = qpu_remove,
};
module_virtio_driver(qpu_driver);

MODULE_DESCRIPTION("Simulated quantum device for Virtax machines");
MODULE_AUTHOR("Team Spirit");
MODULE_LICENSE("GPL");
