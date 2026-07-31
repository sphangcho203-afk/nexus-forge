//go:build darwin

package term

import (
	"fmt"
	"syscall"
	"time"
)

func fdReady(fd int, timeout time.Duration) (bool, error) {
	var set syscall.FdSet
	index := fd / 32
	shift := uint(fd % 32)
	if index < 0 || index >= len(set.Bits) {
		return false, fmt.Errorf("file descriptor out of range: %d", fd)
	}
	set.Bits[index] |= 1 << shift
	tv := syscall.NsecToTimeval(timeout.Nanoseconds())
	if err := syscall.Select(fd+1, &set, nil, nil, &tv); err != nil {
		return false, err
	}
	return set.Bits[index]&(1<<shift) != 0, nil
}
