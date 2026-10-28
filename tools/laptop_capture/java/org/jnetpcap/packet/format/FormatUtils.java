package org.jnetpcap.packet.format;

/** Offline address formatting adapter. It performs no DNS lookup or capture. */
public final class FormatUtils {
    private FormatUtils() {}
    public static String ip(byte[] address) {
        if (address.length != 4) throw new IllegalArgumentException("Only IPv4 is supported");
        return (address[0] & 255) + "." + (address[1] & 255) + "." +
               (address[2] & 255) + "." + (address[3] & 255);
    }
}
