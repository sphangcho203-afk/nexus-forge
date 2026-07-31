//go:build linux || android

package term

import (
	"fmt"
	"syscall"
	"time"
)

func fdReady(fd int, timeout time.Duration) (bool, error) {
	var set syscall.FdSet
	index := fd / 64
	shift := uint(fd % 64)
	if index < 0 || index >= len(set.Bits) {
		return false, fmt.Errorf("file descriptor out of range: %d", fd)
	}
	set.Bits[index] |= 1 << shift
	tv := syscall.NsecToTimeval(timeout.Nanoseconds())
	n, err := syscall.Select(fd+1, &set, nil, nil, &tv)
	if err != nil {
		return false, err
	}
	return n > 0, nil
}
