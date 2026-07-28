#import <Foundation/Foundation.h>
#import <ImageIO/ImageIO.h>
#import <Vision/Vision.h>

static int Fail(NSString *message) {
    fprintf(stderr, "%s\n", message.UTF8String);
    return 2;
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc < 2) {
            return Fail(@"usage: macos_vision_ocr IMAGE_PATH [LANGUAGE_CODES]");
        }

        NSString *imagePath = [NSString stringWithUTF8String:argv[1]];
        NSURL *imageURL = [NSURL fileURLWithPath:imagePath];
        CGImageSourceRef source = CGImageSourceCreateWithURL((__bridge CFURLRef)imageURL, NULL);
        if (source == NULL) {
            return Fail(@"unable to read image source");
        }
        CGImageRef image = CGImageSourceCreateImageAtIndex(source, 0, NULL);
        CFRelease(source);
        if (image == NULL) {
            return Fail(@"unable to decode image");
        }

        VNRecognizeTextRequest *request = [[VNRecognizeTextRequest alloc] init];
        request.recognitionLevel = VNRequestTextRecognitionLevelAccurate;
        request.usesLanguageCorrection = YES;
        if (@available(macOS 13.0, *)) {
            request.automaticallyDetectsLanguage = YES;
        }
        if (argc >= 3) {
            NSString *languageString = [NSString stringWithUTF8String:argv[2]];
            NSArray<NSString *> *languages = [languageString componentsSeparatedByString:@","];
            NSError *languageError = nil;
            NSArray<NSString *> *supportedLanguages = [request supportedRecognitionLanguagesAndReturnError:&languageError];
            NSMutableArray<NSString *> *selectedLanguages = [NSMutableArray array];
            for (NSString *language in languages) {
                if ([supportedLanguages containsObject:language]) {
                    [selectedLanguages addObject:language];
                }
            }
            if (selectedLanguages.count > 0) {
                request.recognitionLanguages = selectedLanguages;
            }
        }

        VNImageRequestHandler *handler = [[VNImageRequestHandler alloc] initWithCGImage:image options:@{}];
        NSError *recognitionError = nil;
        BOOL succeeded = [handler performRequests:@[request] error:&recognitionError];
        CGImageRelease(image);
        if (!succeeded) {
            return Fail([NSString stringWithFormat:@"Vision OCR failed: %@", recognitionError.localizedDescription]);
        }

        NSMutableArray<NSString *> *lines = [NSMutableArray array];
        double confidenceTotal = 0.0;
        for (VNRecognizedTextObservation *observation in request.results) {
            VNRecognizedText *candidate = [[observation topCandidates:1] firstObject];
            if (candidate == nil) {
                continue;
            }
            NSString *text = [candidate.string stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
            if (text.length == 0) {
                continue;
            }
            [lines addObject:text];
            confidenceTotal += candidate.confidence;
        }

        double averageConfidence = lines.count == 0 ? 0.0 : confidenceTotal / lines.count;
        NSDictionary *payload = @{
            @"text": [lines componentsJoinedByString:@"\n"],
            @"confidence": @(averageConfidence),
            @"line_count": @(lines.count),
        };
        NSError *jsonError = nil;
        NSData *jsonData = [NSJSONSerialization dataWithJSONObject:payload options:0 error:&jsonError];
        if (jsonData == nil) {
            return Fail([NSString stringWithFormat:@"unable to encode OCR result: %@", jsonError.localizedDescription]);
        }
        fwrite(jsonData.bytes, 1, jsonData.length, stdout);
        fputc('\n', stdout);
        return 0;
    }
}
