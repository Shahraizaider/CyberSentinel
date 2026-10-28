import cic.cs.unb.ca.jnetpcap.BasicPacketInfo;
import cic.cs.unb.ca.jnetpcap.FlowFeature;
import cic.cs.unb.ca.jnetpcap.FlowGenerator;
import cic.cs.unb.ca.jnetpcap.IdGenerator;
import java.io.BufferedReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;

/** Feeds decoded packet metadata to the pinned, unmodified CICFlowMeter classes. */
public final class OfflineFlows {
    private static byte[] address(String text) {
        String[] parts = text.split("\\.");
        if (parts.length != 4) throw new IllegalArgumentException("IPv4 expected");
        byte[] result = new byte[4];
        for (int i = 0; i < 4; i++) {
            int value = Integer.parseInt(parts[i]);
            if (value < 0 || value > 255) throw new IllegalArgumentException("Invalid IPv4 octet");
            result[i] = (byte) value;
        }
        return result;
    }
    public static void main(String[] args) throws Exception {
        if (args.length != 2) throw new IllegalArgumentException("Input TSV and new output CSV required");
        Path output = Path.of(args[1]).toAbsolutePath();
        if (Files.exists(output)) throw new IllegalArgumentException("Output already exists");
        // Same 120-second flow timeout and five-second activity threshold as the upstream GUI.
        FlowGenerator flows = new FlowGenerator(true, 120_000_000L, 5_000_000L);
        IdGenerator ids = new IdGenerator();
        long count = 0;
        long previous = Long.MIN_VALUE;
        try (BufferedReader reader = Files.newBufferedReader(Path.of(args[0]), StandardCharsets.UTF_8)) {
            for (String line; (line = reader.readLine()) != null;) {
                String[] p = line.split("\t", -1);
                if (p.length != 10) throw new IllegalArgumentException("Ten metadata fields required");
                long timestamp = Long.parseLong(p[0]);
                if (timestamp < previous) throw new IllegalArgumentException("Packet timestamps are out of order");
                previous = timestamp;
                int protocol = Integer.parseInt(p[5]);
                if (protocol != 6 && protocol != 17) throw new IllegalArgumentException("TCP/UDP required");
                BasicPacketInfo packet = new BasicPacketInfo(address(p[1]), address(p[2]),
                    Integer.parseInt(p[3]), Integer.parseInt(p[4]), protocol, timestamp, ids);
                packet.setHeaderBytes(Long.parseLong(p[6]));
                packet.setPayloadBytes(Long.parseLong(p[7]));
                packet.setTCPWindow(Integer.parseInt(p[8]));
                int flags = Integer.parseInt(p[9]);
                packet.setFlagFIN((flags & 1) != 0);
                packet.setFlagSYN((flags & 2) != 0);
                packet.setFlagRST((flags & 4) != 0);
                packet.setFlagPSH((flags & 8) != 0);
                packet.setFlagACK((flags & 16) != 0);
                packet.setFlagURG((flags & 32) != 0);
                packet.setFlagECE((flags & 64) != 0);
                packet.setFlagCWR((flags & 128) != 0);
                flows.addPacket(packet);
                count++;
            }
        }
        int flowCount = flows.dumpLabeledFlowBasedFeatures(output.getParent().toString() +
            java.io.File.separator, output.getFileName().toString(), FlowFeature.getHeader());
        if (!Files.isRegularFile(output)) throw new IllegalStateException("CSV output was not created");
        System.out.println("packets=" + count + ",flows=" + flowCount);
    }
}
